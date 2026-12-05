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
        // TEMPORARY (2026-12-05): mac-mini-wiit1 came back from a reboot with
        // Docker and the site tunnel up but without working remote access
        // (Tailscale passes no traffic). This stage records the state and
        // restarts Tailscale. It will be reverted as soon as SSH is back.
        stage('Restore remote access') {
            steps {
                sh '''
                    set +e
                    TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale
                    DIR="$HOME/rescue"
                    LOG="$DIR/remote-access-$(date +%Y%m%d-%H%M%S).log"
                    mkdir -p "$DIR"
                    rm -f "$DIR/OK"

                    # macOS has no timeout(1); never let a probe hang the build.
                    run() { perl -e 'alarm shift; exec @ARGV' "$@"; }

                    snap() {
                        echo "===== $1 @ $(date '+%H:%M:%S') ====="
                        uptime
                        last reboot | head -2
                        who
                        echo "--- processes"
                        pgrep -lf -i 'tailscale|teamviewer' | cut -c1-160
                        echo "--- tailscale status"
                        run 15 "$TS" status 2>&1 | head -12
                        run 15 "$TS" status --json 2>/dev/null | /usr/bin/python3 -c 'import sys, json; d = json.load(sys.stdin); s = d.get("Self", {}); print("backend:", d.get("BackendState"), "| online:", s.get("Online"), "| relay:", repr(s.get("Relay")), "| ips:", s.get("TailscaleIPs")); print("health:", d.get("Health"))' 2>&1
                        echo "--- netcheck"
                        run 25 "$TS" netcheck 2>&1 | head -14
                        echo "--- network"
                        ifconfig | grep -E "^[a-z0-9]+:|inet " | cut -c1-120
                        route -n get default 2>/dev/null | grep -E "gateway|interface"
                    }

                    # The operator touches $DIR/OK over SSH once SSH works again,
                    # so the stage only escalates while access is still broken.
                    waitok() {
                        i=0
                        while [ "$i" -lt "$1" ]; do
                            [ -f "$DIR/OK" ] && return 0
                            sleep 3
                            i=$((i + 3))
                        done
                        return 1
                    }

                    main() {
                        snap "before"
                        if waitok 9; then echo "RESULT: access already works"; return 0; fi

                        echo "===== step A: tailscale down/up @ $(date '+%H:%M:%S') ====="
                        run 15 "$TS" down 2>&1
                        sleep 3
                        run 30 "$TS" up 2>&1
                        if waitok 60; then snap "after A"; echo "RESULT: fixed by down/up"; return 0; fi
                        snap "after A (still no access)"

                        echo "===== step B: relaunch Tailscale.app @ $(date '+%H:%M:%S') ====="
                        killall Tailscale 2>&1
                        sleep 4
                        open -g -a Tailscale 2>&1
                        sleep 12
                        run 30 "$TS" up 2>&1
                        if waitok 75; then snap "after B"; echo "RESULT: fixed by relaunching the app"; return 0; fi
                        snap "after B (still no access)"

                        echo "--- recent Tailscale log lines"
                        run 45 log show --last 25m --style compact --predicate 'process CONTAINS[c] "tailscale"' 2>/dev/null | tail -60 | cut -c1-240
                        echo "RESULT: not fixed"
                        return 1
                    }

                    main 2>&1 | tee -a "$LOG"
                    echo "log saved to $LOG"
                    [ -f "$DIR/OK" ] || { echo "Remote access was not restored." >&2; exit 1; }
                '''
            }
        }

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
