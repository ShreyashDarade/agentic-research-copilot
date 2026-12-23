# Contains the changelog, so the same image runs in Docker Compose and Kubernetes.
FROM liquibase/liquibase:5.0.5
# Liquibase 5 no longer bundles JDBC drivers, so the PostgreSQL driver is added here.
RUN lpm add postgresql --global
COPY root-changelog.yaml /liquibase/changelog/
COPY changes /liquibase/changelog/changes
COPY vendor /liquibase/changelog/vendor
ENV LIQUIBASE_COMMAND_CHANGELOG_FILE=root-changelog.yaml \
    LIQUIBASE_ANALYTICS_ENABLED=false
