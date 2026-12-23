# Contains the changelog, so the same image runs in Docker Compose and Kubernetes.
FROM liquibase/liquibase:5.0.5
# Liquibase 5 no longer bundles JDBC drivers. The checksum pins the exact PostgreSQL driver.
ADD --chmod=644 --checksum=sha256:9776fca62dfc84f312d5c1aff9791f6f3cf56d518a8eca4a3a8dca7a95ef8881 \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.15/postgresql-42.7.15.jar \
    /liquibase/lib/
COPY root-changelog.yaml /liquibase/changelog/
COPY changes /liquibase/changelog/changes
COPY vendor /liquibase/changelog/vendor
ENV LIQUIBASE_COMMAND_CHANGELOG_FILE=root-changelog.yaml \
    LIQUIBASE_ANALYTICS_ENABLED=false
