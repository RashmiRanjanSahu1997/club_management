# translations/messages.py

MESSAGES = {
    "en": {
        "LOGIN_SUCCESS": "Login successful.",
        "INVALID_CREDENTIALS": "Invalid email or password.",
        "VERIFY_EMAIL": "Please verify your email before logging in.",
        "LOGIN_SOURCE_REQUIRED": "login_source is required and must be 'app' or 'web'.",
        "NORMAL_USER_WEB_RESTRICT": "Normal users may only login from the mobile app.",
        "SUPERADMIN_APP_RESTRICT": "Super admins may only login from the web dashboard.",
        "USER_FETCH_SUCCESS": "User fetched successfully",
        "PROFILE_UPDATED_SUCCESS": "Profile updated successfully",
        "PROFILE_PARTIAL_UPDATED_SUCCESS": "Profile partially updated successfully",
        "VALIDATION_ERROR": "Validation error",
        # add more keys as needed...
    },
    "nl": {
        "LOGIN_SUCCESS": "Inloggen succesvol.",
        "INVALID_CREDENTIALS": "Ongeldig e-mailadres of wachtwoord.",
        "VERIFY_EMAIL": "Bevestig uw e-mailadres voordat u inlogt.",
        "LOGIN_SOURCE_REQUIRED": "login_source is vereist en moet 'app' of 'web' zijn.",
        "NORMAL_USER_WEB_RESTRICT": "Normale gebruikers kunnen alleen inloggen via de mobiele app.",
        "SUPERADMIN_APP_RESTRICT": "Superbeheerders kunnen alleen inloggen via het webdashboard.",
        "USER_FETCH_SUCCESS": "Gebruiker succesvol opgehaald",
        "PROFILE_UPDATED_SUCCESS": "Profiel succesvol bijgewerkt",
        "PROFILE_PARTIAL_UPDATED_SUCCESS": "Profiel gedeeltelijk bijgewerkt",
        "VALIDATION_ERROR": "Validatiefout",
        # add more keys as needed...
    },
    "NOT_ENOUGH_SPOTS": {
    "en": "Not enough spots available. Only {remaining} left.",
    "nl": "Niet genoeg beschikbare plaatsen. Er zijn nog maar {remaining} over."
}

}

DEFAULT_LANG = "en"
VALID_LANGS = ("en", "nl")

# translations/messages.py (append these keys)

# EN
MESSAGES["en"].update({
    "EMAIL_REQUIRED": "Email is required.",
    "NO_USER_FOUND": "No user found with this email.",
    "PASSWORD_RESET_LINK_SENT": "Password reset link has been sent to your email.",
    "ALL_FIELDS_REQUIRED": "All fields are required.",
    "PASSWORDS_DO_NOT_MATCH": "Passwords do not match.",
    "INVALID_UID": "Invalid UID.",
    "INVALID_OR_EXPIRED_TOKEN": "Invalid or expired token.",
    "PASSWORD_RESET_SUCCESS": "Password reset successful.",
    "RESET_EMAIL_SUBJECT": "Reset Your Password",
    # simple email body lines (you can make richer HTML templates if you want)
    "RESET_EMAIL_LINE1": "You requested a password reset.",
    "RESET_EMAIL_CLICK_BTN": "Reset Password",
    "RESET_EMAIL_EXPIRE": "This link will expire in 10 minutes.",
    "RESET_EMAIL_IGNORE": "If you did not request this, please ignore this email."
})

# NL
MESSAGES["nl"].update({
    "EMAIL_REQUIRED": "E-mail is vereist.",
    "NO_USER_FOUND": "Geen gebruiker gevonden met dit e-mailadres.",
    "PASSWORD_RESET_LINK_SENT": "Wachtwoordresetlink is naar uw e-mailadres verzonden.",
    "ALL_FIELDS_REQUIRED": "Alle velden zijn verplicht.",
    "PASSWORDS_DO_NOT_MATCH": "Wachtwoorden komen niet overeen.",
    "INVALID_UID": "Ongeldige UID.",
    "INVALID_OR_EXPIRED_TOKEN": "Ongeldige of verlopen token.",
    "PASSWORD_RESET_SUCCESS": "Wachtwoord succesvol opnieuw ingesteld.",
    "RESET_EMAIL_SUBJECT": "Stel uw wachtwoord opnieuw in",
    "RESET_EMAIL_LINE1": "U heeft een verzoek ingediend om uw wachtwoord opnieuw in te stellen.",
    "RESET_EMAIL_CLICK_BTN": "Wachtwoord opnieuw instellen",
    "RESET_EMAIL_EXPIRE": "Deze link verloopt over 10 minuten.",
    "RESET_EMAIL_IGNORE": "Als u dit niet heeft aangevraagd, negeer dan deze e-mail."
})


# translations/messages.py (append)

MESSAGES["en"].update({
    "USER_REGISTERED_SUCCESS": "User registered successfully. Check your email to verify your account.",
    "USER_CREATED_EMAIL_FAILED": "User created but sending verification email failed.",
    "EMAIL_REQUIRED": "Email is required.",  # if not already present
    "PASSWORDS_DO_NOT_MATCH": "Passwords do not match.",  # if not already present
    "REQUEST_INVALID": "Request is invalid.",
})

MESSAGES["nl"].update({
    "USER_REGISTERED_SUCCESS": "Gebruiker succesvol geregistreerd. Controleer uw e-mail om uw account te verifiëren.",
    "USER_CREATED_EMAIL_FAILED": "Gebruiker aangemaakt, maar het verzenden van de verificatiemail is mislukt.",
    "EMAIL_REQUIRED": "E-mail is vereist.",
    "PASSWORDS_DO_NOT_MATCH": "Wachtwoorden komen niet overeen.",
    "REQUEST_INVALID": "Verzoek is ongeldig.",
})
# translations/messages.py (append)
MESSAGES["en"].update({
    "PROFILE_SAVED_SUCCESS": "Profile saved successfully.",
    "NAME_INVALID": "Name may only contain letters, spaces, dots, apostrophes, and hyphens.",
    "JOB_TITLE_INVALID": "Job title may only contain letters, spaces, and basic punctuation (& , . ' -).",
    "CONTACT_INVALID": "Contact number may only contain digits, spaces, hyphens, plus signs, and parentheses.",
    "FIELD_REQUIRED": "This field is required.",
    "INVALID_DATA": "Invalid data."
})

MESSAGES["nl"].update({
    "PROFILE_SAVED_SUCCESS": "Profiel succesvol opgeslagen.",
    "NAME_INVALID": "Naam mag alleen letters, spaties, punten, apostroffen en koppeltekens bevatten.",
    "JOB_TITLE_INVALID": "Functietitel mag alleen letters, spaties en basisinterpunctie (& , . ' -) bevatten.",
    "CONTACT_INVALID": "Telefoonnummer mag alleen cijfers, spaties, streepjes, plustekens en haakjes bevatten.",
    "FIELD_REQUIRED": "Dit veld is verplicht.",
    "INVALID_DATA": "Ongeldige gegevens."
})

# translations/messages.py (append)

MESSAGES["en"].update({
    "ALREADY_ADMIN": "You are already the Admin of this club.",
    "ALREADY_REQUESTED_TO_JOIN": "You have already requested to join this club.",
    "JOIN_REQUEST_SUBMITTED": "Join request submitted successfully."
})

MESSAGES["nl"].update({
    "ALREADY_ADMIN": "U bent al beheerder van deze club.",
    "ALREADY_REQUESTED_TO_JOIN": "U heeft al een verzoek ingediend om lid te worden van deze club.",
    "JOIN_REQUEST_SUBMITTED": "Aanvraag om lid te worden is succesvol ingediend."
})

# translations/messages.py additions
MESSAGES["en"].update({
    "VERIFY_EMAIL_SUBJECT": "Verify your email for BizApp",
    "VERIFY_EMAIL_SALUTATION": "Hi {name},",  # note: you'll format if you prefer
    "VERIFY_EMAIL_LINE1": "Thanks for registering. Please verify your email by clicking the button below:",
    "VERIFY_EMAIL_BUTTON": "Verify Email",
    "VERIFY_EMAIL_FALLBACK": "If the button doesn’t work, copy and paste this link into your browser:",
    "VERIFY_EMAIL_IGNORE": "If you did not sign up, please ignore this email."
})

MESSAGES["nl"].update({
    "VERIFY_EMAIL_SUBJECT": "Bevestig uw e-mail voor BizApp",
    "VERIFY_EMAIL_SALUTATION": "Hallo {name},",
    "VERIFY_EMAIL_LINE1": "Dank u voor uw registratie. Bevestig uw e-mailadres door op onderstaande knop te klikken:",
    "VERIFY_EMAIL_BUTTON": "E-mail bevestigen",
    "VERIFY_EMAIL_FALLBACK": "Als de knop niet werkt, kopieer en plak dan deze link in uw browser:",
    "VERIFY_EMAIL_IGNORE": "Als u zich niet hebt geregistreerd, negeer dan deze e-mail."
})


# English
MESSAGES["en"].update({
    "INVALID_EMAIL": "Invalid email.",
    "NO_USER_FOUND": "No user found with this email.",
    "OTP_EMAIL_SUBJECT": "Your password reset OTP",
    "OTP_EMAIL_LINE1": "Your OTP is:",
    "OTP_EMAIL_EXPIRE": "This code expires in 10 minutes.",
    "OTP_EMAIL_IGNORE": "If you didn’t request this, you can ignore this email.",
    "EMAIL_SEND_FAILED": "Failed to send email. Please try again later.",
    "OTP_SENT": "OTP sent to your email address.",
    "INVALID_OTP_REQUEST": "Invalid OTP request.",
    "INVALID_OTP": "Invalid OTP.",
    "OTP_EXPIRED": "OTP has expired.",
    "OTP_VERIFIED": "OTP verified. Use token to reset password."
})

# Dutch
MESSAGES["nl"].update({
    "INVALID_EMAIL": "Ongeldig e-mailadres.",
    "NO_USER_FOUND": "Geen gebruiker gevonden met dit e-mailadres.",
    "OTP_EMAIL_SUBJECT": "Uw wachtwoordreset OTP",
    "OTP_EMAIL_LINE1": "Uw OTP is:",
    "OTP_EMAIL_EXPIRE": "Deze code verloopt over 10 minuten.",
    "OTP_EMAIL_IGNORE": "Als u dit niet heeft aangevraagd, negeer dan deze e-mail.",
    "EMAIL_SEND_FAILED": "E-mail kon niet worden verzonden. Probeer het later opnieuw.",
    "OTP_SENT": "OTP is verzonden naar uw e-mailadres.",
    "INVALID_OTP_REQUEST": "Ongeldig OTP-verzoek.",
    "INVALID_OTP": "Ongeldige OTP.",
    "OTP_EXPIRED": "OTP is verlopen.",
    "OTP_VERIFIED": "OTP geverifieerd. Gebruik token om wachtwoord opnieuw in te stellen."
})
# translations/messages.py
MESSAGES["en"].update({
    "EMAIL_ALREADY_EXISTS": "A user with this email already exists.",
    "EITHER_URL_OR_SHORTBIO_REQUIRED": "Either url or both short bio and job title are required.",
        "INVALID_COMPANY_NAME": "Invalid company name. Only letters, spaces, and & . - are allowed.",
        "INSUFFICIENT_DATA_TO_GENERATE": "Insufficient data to generate summary.",
        "SUCCESSFUL": "successful",
        "QUEUED_FOR_PROCESSING": "Your request has been queued for processing.",
        "UNEXPECTED_ERROR": "An unexpected error occurred. Please try again.",
        "EVENT_REG_CREATED_SUCCESS": "Event registration created successfully.",
"MEMBER_NOT_APPROVED": "Only approved members can register or update event registrations.",
"MEMBER_NOT_JOINED": "Only members of the event's club can register or update registrations.",
"NOT_ENOUGH_SPOTS": "Not enough spots available. Only {remaining} left.",
"FIELD_CANNOT_BE_UPDATED": "{field} cannot be updated.",
"EVENT_REG_CREATED_SUCCESS": "Event registration created successfully.",
"MEMBER_NOT_APPROVED": "Only approved members can register or update event registrations.",
"MEMBER_NOT_JOINED": "Only members of the event's club can register or update registrations.",
"NOT_ENOUGH_SPOTS": "Not enough spots available. Only {remaining} left.",
"FIELD_CANNOT_BE_UPDATED": "{field} cannot be updated.",
"INVALID_ATTENDEES_COUNT": "Invalid attendees_count.",
"ATTENDEES_MUST_POSITIVE": "attendees_count must be greater than 0.",
"MEMBER_REQUIRED": "Member is required.",
"MEMBER_INVALID": "Invalid member.",
"EVENT_REQUIRED": "Event is required.",
"EVENT_INVALID": "Invalid event.",
"UNEXPECTED_ERROR": "An unexpected error occurred. Please try again."


    # (you may keep the original string too, but prefer consistent key)
})

MESSAGES["nl"].update({
    "EMAIL_ALREADY_EXISTS": "Er bestaat al een gebruiker met dit e-mailadres.",
    "EITHER_URL_OR_SHORTBIO_REQUIRED": "Er is een URL of zowel een korte bio als functietitel vereist.",
        "INVALID_COMPANY_NAME": "Ongeldige bedrijfsnaam. Alleen letters, spaties en & . - zijn toegestaan.",
        "INSUFFICIENT_DATA_TO_GENERATE": "Onvoldoende gegevens om een samenvatting te genereren.",
        "SUCCESSFUL": "succesvol",
        "QUEUED_FOR_PROCESSING": "Uw verzoek is in de wachtrij geplaatst voor verwerking.",
        "UNEXPECTED_ERROR": "Er is een onverwachte fout opgetreden. Probeer het opnieuw.",
        "EVENT_REG_CREATED_SUCCESS": "Evenementregistratie succesvol aangemaakt.",
"MEMBER_NOT_APPROVED": "Alleen goedgekeurde leden kunnen zich registreren of registraties bijwerken.",
"MEMBER_NOT_JOINED": "Alleen leden van de club van het evenement kunnen zich registreren of registraties bijwerken.",
"NOT_ENOUGH_SPOTS": "Niet genoeg plaatsen beschikbaar. Er zijn nog maar {remaining} over.",
"FIELD_CANNOT_BE_UPDATED": "{field} kan niet worden bijgewerkt.",
"EVENT_REG_CREATED_SUCCESS": "Evenementregistratie succesvol aangemaakt.",
"MEMBER_NOT_APPROVED": "Alleen goedgekeurde leden kunnen zich registreren of een registratie bijwerken.",
"MEMBER_NOT_JOINED": "Alleen leden van de club van het evenement kunnen zich registreren of een registratie bijwerken.",
"NOT_ENOUGH_SPOTS": "Niet genoeg plaatsen beschikbaar. Er zijn nog {remaining} over.",
"FIELD_CANNOT_BE_UPDATED": "{field} kan niet worden bijgewerkt.",
"INVALID_ATTENDEES_COUNT": "Ongeldig aantal deelnemers.",
"ATTENDEES_MUST_POSITIVE": "Het aantal deelnemers moet groter zijn dan 0.",
"MEMBER_REQUIRED": "Lid is vereist.",
"MEMBER_INVALID": "Ongeldig lid.",
"EVENT_REQUIRED": "Evenement is vereist.",
"EVENT_INVALID": "Ongeldig evenement.",
"UNEXPECTED_ERROR": "Er is een onverwachte fout opgetreden. Probeer het opnieuw.",

})

MESSAGES["en"].update({
    "EVENT_REG_CREATED_SUCCESS": "Event registration created successfully.",
})

MESSAGES["nl"].update({
    "EVENT_REG_CREATED_SUCCESS": "Evenementregistratie succesvol aangemaakt.",
})
