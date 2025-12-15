import os, time, traceback, requests
from typing import Optional
from celery import shared_task
from bs4 import BeautifulSoup
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from django.conf import settings
from users.models import UserProfile
import json
import re
from urllib.parse import urljoin, urlparse
from selenium.webdriver.common.keys import Keys  # ADD THIS IMPORT

from .models import ProfileSummary
from ai_assistant.services.summarizer import generate_summary_with_openai  # <-- use summary only
 
PAGE_LOAD_TIMEOUT = int(os.getenv("PAGE_LOAD_TIMEOUT", getattr(settings, "PAGE_LOAD_TIMEOUT", "60")))
SHORT_WAIT = float(os.getenv("SHORT_WAIT", getattr(settings, "SHORT_WAIT", "1.5")))
 
def _build_uc_options(headless: bool = True) -> uc.ChromeOptions:
    opts = uc.ChromeOptions()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--blink-settings=imagesEnabled=false")
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    return opts
 
def _strip_visible_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    text = soup.get_text(separator="\n", strip=True)
    return "\n".join([line for line in (text or "").splitlines() if line.strip()])

def extract_company_data(html: str, url: str) -> dict:
    """Extract company data including addresses, logo, and social links"""
    soup = BeautifulSoup(html, "html.parser")
    
    # Extract social links
    social_links = extract_social_links(soup)
    
    # Extract addresses  
    raw_addresses = extract_addresses(soup)
    
    # Extract logo
    logo = extract_logo(soup, url)

    # --- EMAIL EXTRACTION ---
    email = None

    # 1. Extract from mailto links
    mailto_links = soup.select("a[href^='mailto:']")
    for link in mailto_links:
        href = (link.get("href") or "").replace("mailto:", "").strip()
        if re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(?:com|in|co\.in|org|net|ai|io|info|biz)$", href, re.IGNORECASE):
            email = href
            break

    # 2. If no email yet → try footer text
    if not email:
        footer = soup.find("footer")
        if footer:
            footer_emails = re.findall(
                r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(?:com|in|co\.in|org|net|ai|io|info|biz)(?=\b)",
                footer.get_text(" ", strip=True),
                re.IGNORECASE
            )
            if footer_emails:
                email = footer_emails[0]

    # 3. Fallback → whole page regex
    if not email:
        all_emails = re.findall(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(?:com|in|co\.in|org|net|ai|io|info|biz)(?=\b)",
            soup.get_text(),
            re.IGNORECASE
        )
        if all_emails:
            email = all_emails[0]
 
    
    # Clean addresses: keep only non-empty, unique, valid ones
    cleaned_addresses = []
    seen = set()
    for _, addr in raw_addresses:
        addr = addr.strip()
        if not addr or len(addr) < 20:
            continue
        norm = normalize_address(addr)
        if norm not in seen:
            seen.add(norm)
            cleaned_addresses.append(addr)

    if not cleaned_addresses:
        cleaned_addresses = ["No address found"]
    
    # Parse individual social media URLs
    facebook_url = None
    instagram_url = None
    linkedin_url = None
    twitter_url = None
    tiktok_url = None
    
    for link in social_links:
        if 'facebook' in link.lower():
            facebook_url = link
        elif 'instagram' in link.lower():
            instagram_url = link
        elif 'linkedin' in link.lower():
            linkedin_url = link
        elif 'twitter' in link.lower():
            twitter_url = link
        elif 'tiktok' in link.lower():
            tiktok_url = link
    
    return {
        'addresses': cleaned_addresses,
        'logo_url': logo,
        # 'social_media_links': list(social_links),
        'facebook_url': facebook_url,
        'instagram_url': instagram_url,
        'linkedin_url': linkedin_url,
        'twitter_url': twitter_url,
        'tiktok_url': tiktok_url,
        'email': email
    }

def extract_social_links(soup):
    """Extract social media links"""
    social_icons = soup.select(
        "a[href*='instagram'], a[href*='facebook'], a[href*='linkedin'], "
        "a[href*='twitter'], a[href*='tiktok']"
    )
    
    # Use a set to remove duplicates
    unique_links = {icon.get("href") for icon in social_icons if icon.get("href")}
    return unique_links

def extract_addresses(soup):
    addresses = []

    # 1. Try structured/section-based detection first
    structured_addresses = extract_structured_addresses(soup)
    addresses.extend(structured_addresses)

    # 2. Footer/heading-based detection
    footer_addresses = extract_footer_addresses(soup)
    addresses.extend(footer_addresses)

    # 3. JSON-LD structured data
    json_addresses = extract_structured_data_addresses(soup)
    addresses.extend(json_addresses)

    # 4. Pattern-based detection only if nothing else found
    if not structured_addresses and not footer_addresses:
        pattern_addresses = extract_pattern_addresses(soup)
        addresses.extend(pattern_addresses)

    return deduplicate_addresses(addresses)

def extract_structured_addresses(soup):
    """Extract addresses from structured sections like office cards, contact sections"""
    addresses = []
    
    # Look for office/address containers
    office_selectors = [
        '[class*="office"]', '[class*="address"]', '[class*="location"]',
        '[class*="contact"]', '[class*="branch"]', '[id*="office"]',
        '[id*="address"]', '[id*="contact"]'
    ]
    
    office_elements = []
    for selector in office_selectors:
        office_elements.extend(soup.select(selector))
    
    # Also look for elements containing office-related text
    office_headers = soup.find_all(text=re.compile(r'office|address|location|branch', re.IGNORECASE))
    for header in office_headers:
        parent = header.parent
        if parent:
            # Get the parent container
            container = parent.find_parent(['div', 'section', 'article'])
            if container:
                office_elements.append(container)
    
    for element in office_elements:
        # Try to extract complete address from this element
        text = element.get_text(" ", strip=True)
        
        # Clean and process the text
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        
        # Group lines that form a complete address
        grouped_addresses = group_address_lines(lines)
        
        for addr in grouped_addresses:
            if is_valid_complete_address(addr):
                addresses.append(("Structured Section", clean_address_text(addr)))
    
    return addresses

def group_address_lines(lines):
    """Group lines that belong to the same address"""
    addresses = []
    current_address = []
    
    # Address indicators that suggest start of new address
    address_starters = re.compile(r'(head office|branch office|office|address|location|india|usa|uk|canada|australia|germany|france)', re.IGNORECASE)
    
    # Lines that should be excluded
    exclude_patterns = [
        re.compile(r'^(call|email|phone|tel|fax|contact|get in touch)', re.IGNORECASE),
        re.compile(r'^\+?\d[\d\s\-\(\)]+$'),  # Phone numbers only
        re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'),  # Email only
    ]
    
    for line in lines:
        # Skip unwanted lines
        if any(pattern.match(line) for pattern in exclude_patterns):
            continue
            
        # Check if this line starts a new address
        if address_starters.search(line) and current_address:
            # Finish current address
            if current_address:
                addr_text = ' '.join(current_address)
                if len(addr_text) > 20:  # Minimum length for valid address
                    addresses.append(addr_text)
                current_address = []
        
        # Add line to current address if it contains useful info
        if is_address_component(line):
            current_address.append(line)
    
    # Don't forget the last address
    if current_address:
        addr_text = ' '.join(current_address)
        if len(addr_text) > 20:
            addresses.append(addr_text)
    
    return addresses

def is_address_component(line):
    """Check if a line is likely part of an address"""
    if not line or len(line) < 3:
        return False
    
    # Skip lines with only symbols or numbers
    if re.match(r'^[\d\s\-\+\(\)]+$', line):
        return False
    
    # Skip common non-address content
    exclude_words = {
        'privacy', 'policy', 'terms', 'conditions', 'copyright', 'reserved',
        'newsletter', 'subscribe', 'follow', 'social', 'media'
    }
    
    if any(word in line.lower() for word in exclude_words):
        return False
    
    # Include lines with address indicators
    address_indicators = [
        r'\b(street|st|road|rd|avenue|ave|boulevard|blvd|lane|ln|drive|dr|floor|block|tower|building|complex|nr|near)\b',
        r'\b\d{4,6}\b',  # Postal codes
        r'\b(india|usa|uk|canada|australia|germany|france|italy|spain)\b',
        r'\b(gujarat|maharashtra|delhi|mumbai|bangalore|london|new york|california)\b',
        r'\b(office|address|emporio|central|cross|satellite|indore|ahmedabad|london|hayes)\b'
    ]
    
    return any(re.search(pattern, line, re.IGNORECASE) for pattern in address_indicators)

def is_valid_complete_address(address):
    """Check if the extracted text is a valid complete address"""
    if not address or len(address) < 20 or len(address) > 300:
        return False
    
    # Must contain at least one location indicator
    location_patterns = [
        r'\b\d{4,6}\b',  # Postal code
        r'\b(india|usa|uk|canada|australia|germany|france)\b',
        r'\b(gujarat|maharashtra|delhi|mumbai|bangalore|london|california|texas|florida)\b',
    ]
    
    if not any(re.search(pattern, address, re.IGNORECASE) for pattern in location_patterns):
        return False
    
    # Should not be mostly phone numbers or emails
    words = address.split()
    non_contact_words = [w for w in words if not re.match(r'^[\d\+\-\(\)\s@.]+$', w)]
    
    return len(non_contact_words) >= len(words) * 0.6  # At least 60% non-contact words

def deduplicate_addresses(addresses):
    cleaned = []
    seen = set()

    for method, addr in addresses:
        norm = normalize_address(addr)

        # Skip if already seen (allow some overlap for similar addresses)
        is_duplicate = False
        for existing in seen:
            if similarity_score(norm, existing) > 0.7:  # 70% similarity threshold
                is_duplicate = True
                break
        
        if not is_duplicate:
            seen.add(norm)
            cleaned.append((method, addr))

    return cleaned

def similarity_score(addr1, addr2):
    """Calculate similarity between two addresses"""
    words1 = set(addr1.lower().split())
    words2 = set(addr2.lower().split())
    
    if not words1 or not words2:
        return 0
    
    intersection = len(words1.intersection(words2))
    union = len(words1.union(words2))
    
    return intersection / union if union > 0 else 0

def normalize_address(addr):
    """Normalize address for deduplication"""
    addr = addr.lower()
    addr = re.sub(r'\s+', ' ', addr)
    addr = re.sub(r'[.,!?]', '', addr)
    return addr.strip()

def extract_footer_addresses(soup):
    """Extract addresses specifically from footer or labeled ADDRESS sections"""
    addresses = []
    
    # Look for footer elements
    footer = soup.find('footer')
    if footer:
        text = footer.get_text(" ", strip=True)
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        grouped = group_address_lines(lines)
        
        for addr in grouped:
            if is_valid_complete_address(addr):
                addresses.append(("Footer Section", clean_address_text(addr)))
    
    # Look for any heading or label containing "Address"
    address_headers = soup.find_all(string=re.compile(r'address|office|location', re.IGNORECASE))
    
    for header in address_headers:
        parent = header.parent
        if parent:
            # Get the container that might hold the address
            container = parent.find_parent(['div', 'section'])
            if container:
                text = container.get_text(" ", strip=True)
                lines = [line.strip() for line in text.split('\n') if line.strip()]
                grouped = group_address_lines(lines)
                
                for addr in grouped:
                    if is_valid_complete_address(addr) and len(addr) < 250:
                        addresses.append(("Footer Section", clean_address_text(addr)))
    
    return addresses

def extract_structured_data_addresses(soup):
    """Extract addresses from structured data (JSON-LD, microdata)"""
    addresses = []
    
    # JSON-LD structured data
    json_scripts = soup.find_all('script', type='application/ld+json')
    for script in json_scripts:
        try:
            data = json.loads(script.string)
            if isinstance(data, dict):
                addr = extract_address_from_json(data)
                if addr:
                    addresses.append(("JSON-LD", addr))
            elif isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        addr = extract_address_from_json(item)
                        if addr:
                            addresses.append(("JSON-LD", addr))
        except (json.JSONDecodeError, AttributeError):
            continue
    
    # Microdata
    microdata_addresses = soup.find_all(attrs={"itemtype": re.compile(r"PostalAddress|Organization|LocalBusiness")})
    for element in microdata_addresses:
        addr_parts = []
        street = element.find(attrs={"itemprop": "streetAddress"})
        if street:
            addr_parts.append(street.get_text().strip())
        
        city = element.find(attrs={"itemprop": "addressLocality"})
        if city:
            addr_parts.append(city.get_text().strip())
            
        state = element.find(attrs={"itemprop": "addressRegion"})
        if state:
            addr_parts.append(state.get_text().strip())
            
        postal = element.find(attrs={"itemprop": "postalCode"})
        if postal:
            addr_parts.append(postal.get_text().strip())
        
        if addr_parts:
            addresses.append(("Microdata", ", ".join(addr_parts)))
    
    return addresses

def extract_address_from_json(data):
    """Extract address from JSON-LD data"""
    if not isinstance(data, dict):
        return None
    
    # Look for address in various formats
    address_keys = ['address', 'location', 'contactPoint']
    for key in address_keys:
        if key in data:
            addr_data = data[key]
            if isinstance(addr_data, dict):
                addr_parts = []
                for addr_key in ['streetAddress', 'addressLocality', 'addressRegion', 'postalCode', 'addressCountry']:
                    if addr_key in addr_data:
                        addr_parts.append(str(addr_data[addr_key]))
                if addr_parts:
                    return ", ".join(addr_parts)
            elif isinstance(addr_data, str):
                return addr_data
    
    return None

def extract_pattern_addresses(soup):
    """Extract addresses using regex patterns - fallback method"""
    addresses = []
    exclude_words = {"sales", "hr", "careers", "jobs", "support", "contact", "email", "privacy", "policy"}
    
    # Get text from the entire page
    page_text = soup.get_text(" ", strip=True)
    lines = [line.strip() for line in page_text.split("\n") if line.strip()]
    
    # Group lines into potential addresses
    grouped = group_address_lines(lines)
    
    for addr in grouped:
        # Skip if contains excluded words
        if any(word in addr.lower() for word in exclude_words):
            continue
            
        if is_valid_complete_address(addr):
            addresses.append(("Pattern Match", clean_address_text(addr)))

    return addresses

def clean_address_text(text):
    """Clean address text more thoroughly"""
    if not text:
        return ""
    
    # Remove extra whitespace and newlines
    text = re.sub(r'\s+', ' ', text.strip())
    
    # Remove common non-address text that might be attached
    unwanted_patterns = [
        r'\b(?:newsletter|receive|regular|up-to-date|information|about|our|work|organisation|find|scholarships|offices|worldwide|strategy|press|useful|links)\b.*',
        r'\bAll addresses in.*',
        r'\bDADD.*',
        r'\b(?:call us|email us|get in touch|contact us)\b.*',
        r'\b(?:privacy policy|terms|conditions|copyright|reserved)\b.*'
    ]
    
    for pattern in unwanted_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    
    # Clean up punctuation and extra spaces
    text = re.sub(r'\s*,\s*,\s*', ', ', text)  # Remove double commas
    text = re.sub(r'\s+', ' ', text)  # Multiple spaces to single
    text = text.strip(', ')  # Remove leading/trailing commas and spaces
    
    return text

def extract_logo(soup, base_url):
    """Extract the website logo URL with improved detection (supports SVGs)"""
    logo_keywords = re.compile(r"(logo|brand|custom-logo|site-logo)", re.I)

    # 1. Check <img> tags
    img = soup.find("img", attrs={"alt": logo_keywords}) \
        or soup.find("img", class_=logo_keywords) \
        or soup.find("img", id=logo_keywords)

    if not img:
        header = soup.find("header")
        if header:
            img = header.find("img", class_=logo_keywords) or header.find("img")
        if not img:
            branding = soup.find("div", class_=re.compile("branding", re.I))
            if branding:
                img = branding.find("img")

    if img and img.get("src"):
        return urljoin(base_url, img["src"])

    # 2. Check for inline SVG logos
    svg = soup.find("svg", class_=logo_keywords) or soup.find("svg", id=logo_keywords)
    if svg:
        return "[Inline SVG logo detected]"

    # 3. JSON-LD logo
    json_scripts = soup.find_all("script", type="application/ld+json")
    for script in json_scripts:
        try:
            data = json.loads(script.string)
            if isinstance(data, dict) and "logo" in data:
                return urljoin(base_url, data["logo"])
            elif isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and "logo" in item:
                        return urljoin(base_url, item["logo"])
        except Exception:
            continue

    # 4. Fallback: og:image / twitter:image
    meta_logo = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
    if meta_logo and meta_logo.get("content"):
        return urljoin(base_url, meta_logo["content"])

    # 5. Favicon
    favicon = soup.find("link", rel=re.compile("icon", re.I))
    if favicon and favicon.get("href"):
        return urljoin(base_url, favicon["href"])

    return None
 
def fetch_webpage_content(url: str, headless: bool = True) -> str:
    html = ""
    driver = None
    try:
        options = _build_uc_options(headless=headless)
        
        # Initialize driver without version_main if causing issues
        driver = uc.Chrome(options=options, use_subprocess=True)
        
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        driver.get(url)
        
        try:
            WebDriverWait(driver, 30).until(
                lambda d: d.execute_script("return document.readyState") in ("interactive", "complete")
            )
        except Exception:
            pass
        
        try:
            WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        except Exception:
            pass
        
        time.sleep(SHORT_WAIT)
        html = driver.page_source or ""
        
    except Exception as e:
        print(f"[fetch_webpage_content] error: {e}\n{traceback.format_exc()}")
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
    
    return html

def fetch_webpage_content_fallback(url: str) -> str:
    try:
        resp = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
        )
        if resp.ok and resp.text:
            return resp.text  # Return raw HTML
    except Exception as e:
        print(f"[fallback] requests fetch failed for {url}: {e}")
    return ""

def build_chrome_options(headless=False):
    """Build Chrome options for undetected-chromedriver"""
    opts = uc.ChromeOptions()
    
    if headless:
        opts.add_argument("--headless=new")
    
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
    )
    
    # Set page load strategy
    opts.page_load_strategy = 'eager'
    
    return opts

def build_new_chrome_options(headless=True):
    opts = uc.ChromeOptions()

    if headless:
        opts.add_argument("--headless=new")

    # Required flags for Linux Server stability
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-software-rasterizer")
    opts.add_argument("--disable-gpu-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-extensions")
    opts.add_argument("--disable-infobars")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--single-process")
    opts.add_argument("--disable-logging")
    opts.add_argument("--ignore-certificate-errors")
    opts.add_argument("--allow-running-insecure-content")
    opts.add_argument("--disable-popup-blocking")
    opts.add_argument("--remote-debugging-port=9222")
    opts.add_argument("--incognito")

    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    opts.page_load_strategy = "eager"
    return opts


from selenium.webdriver.common.keys import Keys  # ADD THIS IMPORT

def fetch_linkedin_company_data(linkedin_url: str) -> str:
    """
    Scrape LinkedIn profile or company page.
    EXACT IMPLEMENTATION FROM WORKING TEST CODE
    Returns extracted text or empty string on failure.
    """
    driver = None
    
    try:
        # Check if it's a profile or company URL
        is_profile = "/in/" in linkedin_url
        
        print(f'[LinkedIn] Starting scrape for: {linkedin_url}')
        print(f'[LinkedIn] Type: {"Profile" if is_profile else "Company"}')
        
        # Initialize Chrome - EXACT SAME AS TEST CODE
        print("[LinkedIn] Initializing Chrome...")
        options = build_new_chrome_options(headless=False)  # CHANGE TO True for production
        
        try:
            # driver = uc.Chrome(options=options, headless=True)
            driver = uc.Chrome(options=options, browser_executable_path="/usr/bin/google-chrome")

            print("[LinkedIn] ✓ Chrome initialized with version 141")
        except Exception as e:
            print(f"[LinkedIn] ✗ Failed with version 141: {e}")
            print("[LinkedIn] Trying without version specification...")
            driver= uc.Chrome(options=options,use_subprocess=True,version_main=141)
            print("[LinkedIn] ✓ Chrome initialized")
        
        driver.set_page_load_timeout(60)  # Set back to 60 seconds
        
        # Get credentials from environment
        # email = os.getenv("LINKEDIN_EMAIL")
        # password = os.getenv("LINKEDIN_PASSWORD")
        email = "rashmiranjan.s@latitudetechnolabs.org"
        password = "rashmi8249"
        
        if not email or not password:
            print("[LinkedIn] Missing credentials in environment variables")
            return ""
        
        # Navigate to LinkedIn login - EXACT SAME AS TEST CODE
        print("[LinkedIn] Navigating to LinkedIn login page...")
        driver.get("https://www.linkedin.com/login")
        time.sleep(3)
        print("[LinkedIn] ✓ Login page loaded")
        
        # Login - EXACT SAME AS TEST CODE
        print("[LinkedIn] Attempting to login...")
        try:
            # Enter username
            username_field = WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.ID, "username"))
            )
            username_field.clear()
            username_field.send_keys(email)
            print(f"[LinkedIn] ✓ Entered username: {email}")
            time.sleep(1)
            
            # Enter password
            password_field = driver.find_element(By.ID, "password")
            password_field.clear()
            password_field.send_keys(password)
            print("[LinkedIn] ✓ Entered password")
            time.sleep(1)
            
            # USE ENTER KEY INSTEAD OF CLICKING - This avoids timeout in headless mode
            submit_button = driver.find_element(By.XPATH, "//button[@type='submit']")
            submit_button.click()
            print("✓ Clicked login button")
            
            # Wait for login to complete
            print("Waiting for login to complete...")
            time.sleep(20)
            # password_field.send_keys(Keys.RETURN)
            # print("[LinkedIn] ✓ Submitted login with Enter key")
            
            # # Wait for login to complete - EXACT SAME AS TEST CODE
            # print("[LinkedIn] Waiting for login to complete...")
            time.sleep(60)
            
            # Check current URL
            current_url = driver.current_url
            print(f"[LinkedIn] Current URL: {current_url}")
            
            if "checkpoint" in current_url or "challenge" in current_url:
                print("[LinkedIn] ⚠ Security checkpoint detected!")
                print("[LinkedIn] Waiting additional time for checkpoint...")
                time.sleep(30)  # Extra wait for checkpoint in headless mode
            
            if "feed" in current_url or "mynetwork" in current_url:
                print("[LinkedIn] ✓ Login successful!")
            else:
                print("[LinkedIn] ⚠ Login status unclear, continuing anyway...")
            
        except Exception as e:
            print(f"[LinkedIn] ✗ Login error: {e}")
            traceback.print_exc()
            return ""
        
        # Navigate to profile - EXACT SAME AS TEST CODE
        print(f"[LinkedIn] Navigating to profile: {linkedin_url}")
        driver.get(linkedin_url)
        time.sleep(80)
        print("[LinkedIn] ✓ Profile page loaded")
        
        # Check if we're on the correct page
        current_url = driver.current_url
        if "linkedin.com/in/" not in current_url and "linkedin.com/company/" not in current_url:
            print(f"[LinkedIn] ⚠ Warning: Not on expected page. Current URL: {current_url}")
        
        # Scroll to load content - EXACT SAME AS TEST CODE
        print("[LinkedIn] Scrolling to load dynamic content...")
        try:
            driver.execute_script("window.scrollTo(0, 500);")
            time.sleep(2)
            driver.execute_script("window.scrollTo(0, 1000);")
            time.sleep(2)
            driver.execute_script("window.scrollTo(0, 1500);")
            time.sleep(2)
            print("[LinkedIn] ✓ Scrolling complete")
        except Exception as e:
            print(f"[LinkedIn] ⚠ Scroll error: {e}")
        
        # Extract data - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting profile data...")
        html = driver.page_source
        soup = BeautifulSoup(html, "html.parser")
        
        extracted_data = {}
        
        # Try to extract name - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting name...")
        name_selectors = [
            ("h1", {"class": re.compile(r"text-heading", re.IGNORECASE)}),
            ("h1", {}),
        ]
        for tag, attrs in name_selectors:
            name_elem = soup.find(tag, attrs)
            if name_elem:
                extracted_data['name'] = name_elem.get_text(strip=True)
                print(f"[LinkedIn] ✓ Name: {extracted_data['name']}")
                break
        
        # Try to extract headline - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting headline...")
        headline_selectors = [
            ("div", {"class": re.compile(r"text-body-medium", re.IGNORECASE)}),
        ]
        for tag, attrs in headline_selectors:
            headline_elem = soup.find(tag, attrs)
            if headline_elem:
                extracted_data['headline'] = headline_elem.get_text(strip=True)
                print(f"[LinkedIn] ✓ Headline: {extracted_data['headline'][:100]}...")
                break
        
        # Try to extract About section - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting About section...")
        about_text = ""
        about_selectors = [
            ("section", {"class": re.compile(r"artdeco-card.*about", re.IGNORECASE)}),
            ("section", {"data-section": "summary"}),
            ("div", {"id": "about"}),
            ("section", {"id": "about"}),
        ]
        
        for tag, attrs in about_selectors:
            about_section = soup.find(tag, attrs)
            if about_section:
                about_text = about_section.get_text(separator=" ", strip=True)
                if about_text and len(about_text) > 50:
                    extracted_data['about'] = about_text
                    print(f"[LinkedIn] ✓ About section found: {len(about_text)} characters")
                    print(f"[LinkedIn] Preview: {about_text[:200]}...")
                    break
        
        if not about_text:
            print("[LinkedIn] ✗ About section not found")
        
        # Try to extract Experience section - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting Experience section...")
        experience_text = ""
        exp_selectors = [
            ("section", {"id": re.compile(r"experience", re.IGNORECASE)}),
            ("section", {"data-section": "experience"}),
            ("div", {"id": "experience"}),
        ]
        
        for tag, attrs in exp_selectors:
            exp_section = soup.find(tag, attrs)
            if exp_section:
                experience_text = exp_section.get_text(separator=" ", strip=True)
                if experience_text and len(experience_text) > 50:
                    extracted_data['experience'] = experience_text
                    print(f"[LinkedIn] ✓ Experience section found: {len(experience_text)} characters")
                    print(f"[LinkedIn] Preview: {experience_text[:200]}...")
                    break
        
        if not experience_text:
            print("[LinkedIn] ✗ Experience section not found")
        
        # Fallback: Extract all text from main - EXACT SAME AS TEST CODE
        print("[LinkedIn] Extracting all text from main content...")
        main_content = soup.find("main")
        if main_content:
            all_text = main_content.get_text(separator=" ", strip=True)
            all_text = " ".join(all_text.split())  # Clean whitespace
            extracted_data['all_text'] = all_text
            print(f"[LinkedIn] ✓ Main content extracted: {len(all_text)} characters")
            print(f"[LinkedIn] Preview: {all_text[:300]}...")
        else:
            print("[LinkedIn] ✗ Could not find main content")
        
        # Build final extracted text
        final_text = ""
        
        if 'name' in extracted_data:
            final_text += f"Name: {extracted_data['name']}\n\n"
        
        if 'headline' in extracted_data:
            final_text += f"Headline: {extracted_data['headline']}\n\n"
        
        if 'about' in extracted_data:
            final_text += f"About:\n{extracted_data['about']}\n\n"
        
        if 'experience' in extracted_data:
            final_text += f"Experience:\n{extracted_data['experience']}\n\n"
        
        # If we didn't get specific sections, use all_text
        if not final_text and 'all_text' in extracted_data:
            final_text = extracted_data['all_text']
        
        # Summary
        print("[LinkedIn] " + "=" * 50)
        print("[LinkedIn] EXTRACTION SUMMARY")
        print("[LinkedIn] " + "=" * 50)
        print(f"[LinkedIn] Total text extracted: {len(final_text)} characters")
        if final_text:
            print(f"[LinkedIn] Preview: {final_text[:300]}...")
        
        return final_text[:20000]  # Limit to 20k characters
        
    except Exception as e:
        print(f"[LinkedIn] ✗ ERROR: {e}")
        traceback.print_exc()
        return ""
        
    finally:
        if driver:
            print("[LinkedIn] Closing browser...")
            try:
                driver.quit()
                print("[LinkedIn] ✓ Browser closed")
            except Exception as e:
                print(f"[LinkedIn] ⚠ Error closing browser: {e}")


@shared_task(bind=True, max_retries=3)
def process_profile_bio(self, profile_id: str, mode: str = "url"):
    profile = None
    try:
        profile = ProfileSummary.objects.get(id=profile_id)
        profile.status = "processing"
        profile.save()

        if mode != "url":
            raise ValueError("This task now only supports mode='url' for summary generation")
 
        if not profile.url:
            raise ValueError("mode=url but profile.url is empty")
 
        # 1) Try Selenium/UC to get full HTML
        scraped_html = fetch_webpage_content(profile.url)
        # 2) Fallback to plain HTTP if needed
        if not scraped_html or len(scraped_html.strip()) < 200:
            scraped_html = fetch_webpage_content_fallback(profile.url)
 
        if not scraped_html or len(scraped_html.strip()) < 50:
            raise ValueError("Could not extract readable HTML from the URL")
        
        # Extract company data (addresses, logo, social links)
        company_data = extract_company_data(scraped_html, profile.url)
        
        # Save company data to profile
        profile.address = company_data['addresses']
        profile.logo_url = company_data['logo_url']
        # profile.social_media_links = company_data['social_media_links']
        profile.facebook_url = company_data['facebook_url']
        profile.instagram_url = company_data['instagram_url']
        profile.linkedin_url = company_data['linkedin_url']
        profile.twitter_url = company_data['twitter_url']
        profile.tiktok_url = company_data['tiktok_url']
        profile.email = company_data['email']
        
        # Extract text for summary generation
        scraped_text = _strip_visible_text(scraped_html)
        profile.raw_text = scraped_text[:50000]
        profile.save()
 
        snippet = scraped_text[:4000]
        result = generate_summary_with_openai(
            snippet,
            temperature=0.3,
            top_p=0.95,
            timeout=60,
        )
 
        # Store the summary directly in job_description instead of bio_summary
        user_profile = UserProfile.objects.get(user=profile.user)
        user_profile.job_description = result  # Directly store in job_description
        user_profile.save()
 
        profile.status = "completed"
        profile.save()
        return result
 
    except Exception as e:
        if profile:
            profile.status = "failed"
            profile.error_message = f"{str(e)}\n{traceback.format_exc()}"
            profile.save()
        raise self.retry(exc=e, countdown=60)