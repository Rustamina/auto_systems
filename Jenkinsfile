pipeline {
    agent none
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timeout(time: 15, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '15'))
    }
    triggers {
        pollSCM('* * * * *')
    }
    stages {
        stage('CI on Ubuntu') {
            agent { label 'auto-build' }
            stages {
                stage('Checkout') {
                    steps {
                        deleteDir()
                        script {
                            def revision = checkout scm
                            env.API_IMAGE = "auto-systems-api:${revision.GIT_COMMIT}"
                            def configId = sh(script: 'git rev-parse HEAD:monitoring', returnStdout: true).trim()
                            env.MONITORING_VOLUME = "auto_systems_monitoring_${configId}"
                        }
                    }
                }
                stage('Ruff and pytest') {
                    steps {
                        sh '''
                            docker run --rm --user "$(id -u):$(id -g)" \
                                -v "$PWD:/src" -w /src python:3.13-slim sh -ec '
                                    python -m venv /tmp/check
                                    /tmp/check/bin/pip install -q --disable-pip-version-check --no-cache-dir -r requirements-dev.txt
                                    /tmp/check/bin/ruff check .
                                    /tmp/check/bin/python -m pytest -q --junitxml=results.xml
                                '
                        '''
                    }
                    post {
                        always {
                            junit testResults: 'results.xml', allowEmptyResults: true
                        }
                    }
                }
                stage('Build image') {
                    steps {
                        sh '''
                            docker build --tag "$API_IMAGE" .
                            docker save --output image.tar "$API_IMAGE"
                            sha256sum image.tar > image.tar.sha256
                        '''
                        stash name: 'release', includes: 'image.tar,image.tar.sha256,docker-compose.yml,ci/deploy.sh,monitoring/**'
                    }
                }
            }
            post {
                always { deleteDir() }
            }
        }
        stage('Deploy and smoke test on Mac') {
            agent { label 'mac-deploy' }
            steps {
                deleteDir()
                unstash 'release'
                sh '''
                    sha256sum -c image.tar.sha256
                    docker load --input image.tar
                '''
                withCredentials([file(credentialsId: 'auto-systems-env', variable: 'APP_ENV')]) {
                    sh 'sh ci/deploy.sh'
                }
            }
            post {
                always { deleteDir() }
            }
        }
    }
}
