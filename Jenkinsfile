pipeline {
    agent any

    environment {
        PATH = "/usr/local/bin:/opt/homebrew/bin:${env.PATH}"
        // Jenkins runs without a GUI session, so the default Docker config's
        // "desktop" credential helper (Keychain) hangs on pulling public images.
        // Use a dedicated config without a credsStore.
        DOCKER_HOST = "unix:///Users/wiit1/.docker/run/docker.sock"
        DOCKER_CONFIG = "/Users/wiit1/.docker-ci-aleksy"
    }

    options {
        disableConcurrentBuilds()
        timeout(time: 20, unit: 'MINUTES')
    }

    stages {
        stage('Build image') {
            steps {
                sh """
                    mkdir -p "\$DOCKER_CONFIG"
                    printf '%s' '{"cliPluginsExtraDirs":["/Applications/Docker.app/Contents/Resources/cli-plugins"]}' > "\$DOCKER_CONFIG/config.json"
                    docker build -t aleksy-bot .
                """
            }
        }

        stage('Deploy') {
            steps {
                sh """
                    mkdir -p ~/Containers/ALEKSY

                    cat > ~/Containers/ALEKSY/docker-compose.yml << 'COMPOSE'
name: aleksy

services:
  aleksy:
    image: aleksy-bot:latest
    container_name: ALEKSY
    restart: unless-stopped
    env_file:
      - .env
    environment:
      TIMEZONE: \${TIMEZONE:-Europe/Warsaw}
COMPOSE

                    docker compose -f ~/Containers/ALEKSY/docker-compose.yml up -d --force-recreate
                """
            }
        }
    }
}
