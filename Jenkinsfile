pipeline {
  agent any

  options {
    buildDiscarder(logRotator(numToKeepStr: '5'))
    disableConcurrentBuilds()
    timestamps()
  }

  environment {
    // Shared across branches
    MM_HOOK_URL = "https://mattermost.latitudetechnolabs.com/hooks/iqw3rh8g1bdijf3817qefm7mco"
    BUILD_URL_TXT = "${JENKINS_URL}job/${JOB_NAME}/${BUILD_NUMBER}/console"
  }

  stages {

    stage('Start Notification') {
      agent any
      steps {
        script {
          mattermostSend(
            color: '#36a64f',
            message: "Pipeline started\nPROJECT: ${env.JOB_NAME}-backend\nBUILD: ${env.BUILD_NUMBER}\nBRANCH: ${env.BRANCH_NAME}",
            endpoint: env.MM_HOOK_URL,
            channel: "bizappzone"
          )
        }
      }
    }

    stage('Checkout') {
      // For Multibranch, Jenkins checks out the correct branch for you
      agent any
      steps {
        checkout scm
        script {
          echo "Checked out branch: ${env.BRANCH_NAME}"
        }
      }
    }

    /* ===================== DEV FLOW ===================== */
    /* ===================== DEV FLOW ===================== */
    stage('DEV • Build & Setup Venv') {
        when { branch 'dev' }
        agent any
        environment {
            ENV = 'dev'
            TARGET = '/home/testyourapp-bizapp-backend/htdocs/bizapp-backend.testyourapp.online/bizapp-backend'
            VENV_DIR = "${TARGET}/venv"
        }
        steps {
            script {
                sshagent(credentials: ['dev-bizapp-backend']) {
                    sh """
                    # Rsync code to remote server excluding migrations
                    rsync -P -r --delete --exclude '*/migrations/' -e "ssh -p 22 -oStrictHostKeyChecking=no" * testyourapp-bizapp-backend@138.201.136.139:${TARGET}

                    # Run remote commands
                    ssh -p 22 -oStrictHostKeyChecking=no testyourapp-bizapp-backend@138.201.136.139 '
                        set -e

                        # Ensure target exists
                        mkdir -p ${TARGET}

                        # Create virtual environment if missing
                        if [ ! -d "${VENV_DIR}" ]; then
                            python3 -m venv ${VENV_DIR}
                        fi

                        # Activate venv
                        . ${VENV_DIR}/bin/activate

                        # Upgrade pip and install dependencies
                        pip install --upgrade pip
                        pip install -r ${TARGET}/requirements.txt

                        # Django DB tasks
                        ${VENV_DIR}/bin/python ${TARGET}/manage.py makemigrations users clubs events news ai_assistant ai_matchmaking notifications
                        ${VENV_DIR}/bin/python ${TARGET}/manage.py migrate
                        ${VENV_DIR}/bin/python ${TARGET}/manage.py seed_rbac

                        # Restart backend service
                        sudo systemctl restart bizapp.service
                        sudo systemctl restart celery_*
                    '
                    """
                }
            }
        }      
    }


    /* ===================== STAGE FLOW ===================== */
    stage('STAGE • Build & Setup Venv') {
      // Run staging flow only on the staging node
      when { branch 'stage' }
      agent { label 'bizzapp-backend' }
      environment {
        ENV = 'stage'
        TARGET = '/var/www/html/bizapp-backend'
        VENV_DIR = "${TARGET}/env"
      }
      steps {
        sh """
          sudo chown -R jenkins:jenkins ${TARGET} || true
          rsync -P -r --delete --exclude '*/migrations/' * ${TARGET}
          cd ${TARGET}

          if [ ! -d "${VENV_DIR}" ]; then
            python3 -m venv ${VENV_DIR}
          fi

          . ${VENV_DIR}/bin/activate
          pip install --upgrade pip
          pip install -r requirements.txt

          ${VENV_DIR}/bin/python3 manage.py makemigrations users clubs events news ai_assistant ai_matchmaking notifications
          ${VENV_DIR}/bin/python3 manage.py migrate
          ${VENV_DIR}/bin/python3 manage.py seed_rbac

          sudo chown -R ubuntu:ubuntu ${TARGET} || true
        """
      }
    }

    stage('STAGE • Deployment') {
      when { branch 'stage' }
      agent { label 'bizzapp-backend' }
      steps {
        sh 'sudo systemctl restart bizapp'
      }
    }
  }

  post {
    success {
      script {
        mattermostSend(
          channel: "bizappzone",
          color: "green",
          message: "✅ Success: ${env.JOB_NAME}-backend\nBuild: ${env.BUILD_NUMBER}\nBranch: ${env.BRANCH_NAME}",
          endpoint: env.MM_HOOK_URL
        )
      }
    }
    failure {
      script {
        currentBuild.result = "FAILURE"
        // Console log path differs for multibranch; try fallback if needed
        def logFile = "${JENKINS_HOME}/jobs/${JOB_NAME}/builds/${BUILD_NUMBER}/log"
        def logContent = ""
        try {
          logContent = readFile(logFile)
        } catch (e) {
          echo "Could not read ${logFile}: ${e}"
        }

        mattermostSend(
          channel: "bizappzone",
          color: "red",
          message: "❌ Failed: ${env.JOB_NAME}\nBuild: ${env.BUILD_NUMBER}\nBranch: ${env.BRANCH_NAME}",
          endpoint: env.MM_HOOK_URL,
          attachments: [[
            title: "Console Output",
            color: '#FF0000',
            pretext: (logContent ? "```" + logContent.take(35000) + "```" : "Log not available")
          ]]
        )
      }
    }
    always {
      cleanWs deleteDirs: true, notFailBuild: true
    }
  }
}


