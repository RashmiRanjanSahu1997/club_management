from django.core.management.base import BaseCommand
from users.models import UserDetails, UserProfile
from ai_matchmaking.tasks import upsert_user_embedding, rebuild_faiss_for_all_users
import random

class Command(BaseCommand):
    help = 'Populate test user profiles with meaningful data'
    
    def add_arguments(self, parser):
        parser.add_argument('--count', type=int, default=10, help='Number of profiles to create')
        parser.add_argument('--rebuild-index', action='store_true', help='Rebuild FAISS index after population')

    def handle(self, *args, **options):
        # Sample job titles and descriptions for testing
        job_data = [
            {
                'title': 'Python Developer',
                'description': 'Experienced Python developer specializing in Django, Flask, and data science. Proficient in machine learning, web development, and API design.',
                'skills': ['Python', 'Django', 'Machine Learning', 'PostgreSQL', 'REST API']
            },
            {
                'title': 'Full Stack JavaScript Developer', 
                'description': 'Full-stack developer with expertise in React, Node.js, and modern JavaScript frameworks. Experienced in building scalable web applications.',
                'skills': ['JavaScript', 'React', 'Node.js', 'MongoDB', 'TypeScript']
            },
            {
                'title': 'Data Scientist',
                'description': 'Data scientist with strong background in machine learning, statistical analysis, and data visualization. Python and R expert.',
                'skills': ['Python', 'R', 'Machine Learning', 'Statistics', 'Data Visualization']
            },
            {
                'title': 'DevOps Engineer',
                'description': 'DevOps engineer specializing in cloud infrastructure, CI/CD pipelines, and containerization with Docker and Kubernetes.',
                'skills': ['AWS', 'Docker', 'Kubernetes', 'CI/CD', 'Linux']
            },
            {
                'title': 'Mobile App Developer',
                'description': 'Mobile application developer with experience in iOS and Android development using Swift, Kotlin, and React Native.',
                'skills': ['Swift', 'Kotlin', 'React Native', 'iOS', 'Android']
            },
            {
                'title': 'UI/UX Designer',
                'description': 'Creative UI/UX designer focused on user-centered design, prototyping, and creating intuitive digital experiences.',
                'skills': ['Figma', 'Adobe XD', 'Prototyping', 'User Research', 'Design Systems']
            },
            {
                'title': 'Backend Developer',
                'description': 'Backend developer specializing in scalable server-side applications, microservices architecture, and database optimization.',
                'skills': ['Java', 'Spring Boot', 'Microservices', 'PostgreSQL', 'Redis']
            },
            {
                'title': 'Frontend Developer',
                'description': 'Frontend developer passionate about creating responsive, accessible web applications using modern JavaScript frameworks.',
                'skills': ['React', 'Vue.js', 'CSS3', 'Webpack', 'SCSS']
            },
            {
                'title': 'Machine Learning Engineer',
                'description': 'ML engineer with experience in deploying machine learning models in production, MLOps, and deep learning frameworks.',
                'skills': ['TensorFlow', 'PyTorch', 'MLOps', 'Python', 'Kubernetes']
            },
            {
                'title': 'Project Manager',
                'description': 'Technical project manager with agile methodology expertise, stakeholder management, and cross-functional team leadership.',
                'skills': ['Agile', 'Scrum', 'Project Management', 'Leadership', 'Communication']
            }
        ]
        
        names = [
            'Alex Johnson', 'Sarah Williams', 'Michael Brown', 'Emily Davis', 
            'David Wilson', 'Jessica Garcia', 'James Martinez', 'Ashley Lopez',
            'Christopher Lee', 'Amanda Taylor', 'Daniel Anderson', 'Jennifer White'
        ]
        
        count = options['count']
        created_count = 0
        
        for i in range(count):
            # Get random job data and name
            job = random.choice(job_data)
            name = random.choice(names) + f" {i+1}"  # Add number to make unique
            
            try:
                # Create or get user
                user, created = UserDetails.objects.get_or_create(
                    email=f"test{i+1}@example.com",
                    defaults={'full_name': name}
                )
                
                if created:
                    self.stdout.write(f"Created user: {user.full_name}")
                
                # Create or update profile
                profile, prof_created = UserProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        'job_title': job['title'],
                        'job_description': job['description'],
                    }
                )
                
                if prof_created or not profile.job_title:
                    profile.job_title = job['title']
                    profile.job_description = job['description']
                    profile.save()
                    
                    self.stdout.write(f"Updated profile for: {user.full_name}")
                
                # Generate embedding
                upsert_user_embedding(str(user.id))
                created_count += 1
                
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f"Error creating user {i+1}: {str(e)}")
                )
        
        self.stdout.write(
            self.style.SUCCESS(f"Successfully processed {created_count} users")
        )
        
        if options['rebuild_index']:
            self.stdout.write("Rebuilding FAISS index...")
            try:
                result = rebuild_faiss_for_all_users()
                self.stdout.write(
                    self.style.SUCCESS(f"FAISS index rebuilt successfully")
                )
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f"Error rebuilding index: {str(e)}")
                )
