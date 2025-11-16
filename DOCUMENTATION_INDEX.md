# Documentation Index

Welcome to the Notification Microservice documentation. This index helps you find the right documentation for your needs.

## Quick Start

- **[README.md](README.md)** - Start here! Overview, features, installation, and running locally
- **[SETUP_GUIDE.md](SETUP_GUIDE.md)** - Detailed setup guide for local development

## API Documentation

- **[API_DOCUMENTATION.md](API_DOCUMENTATION.md)** - Complete API reference with examples
  - All endpoints with request/response formats
  - Authentication requirements
  - Error codes and handling
  - Rate limiting details
  - SDK examples (Python, JavaScript/TypeScript)

- **[POSTMAN_SWAGGER_GUIDE.md](POSTMAN_SWAGGER_GUIDE.md)** - Postman and Swagger documentation
  - Postman collection setup and usage
  - Swagger UI and ReDoc access
  - Testing workflows
  - Troubleshooting guide

- **[openapi.yaml](openapi.yaml)** - OpenAPI 3.0 specification
  - Machine-readable API specification
  - Import into Postman, Insomnia, or other tools
  - Generate client SDKs
  - Validate API responses

## Deployment

- **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)** - Production deployment guide
  - Server setup and configuration
  - Nginx configuration
  - Systemd service setup
  - SSL/TLS configuration
  - Database backup and recovery
  - Monitoring and logging
  - Scaling strategies
  - Troubleshooting

- **[deployment/README.md](deployment/README.md)** - Deployment directory overview
  - Docker Compose setup
  - Systemd service files
  - Nginx configuration files
  - Backup scripts

- **[DEPLOYMENT.md](DEPLOYMENT.md)** - Legacy deployment notes

## Technical Guides

### Core Features

- **[PROVIDER_INTEGRATION_GUIDE.md](PROVIDER_INTEGRATION_GUIDE.md)** - Email and push provider integration
- **[TECH_STACK_REFERENCE.md](TECH_STACK_REFERENCE.md)** - Technology stack details
- **[TPRD.md](TPRD.md)** - Technical Product Requirements Document

### Implementation Details

- **[LOGGING_IMPLEMENTATION_SUMMARY.md](LOGGING_IMPLEMENTATION_SUMMARY.md)** - Structured logging implementation
- **[PROMETHEUS_METRICS_IMPLEMENTATION.md](PROMETHEUS_METRICS_IMPLEMENTATION.md)** - Metrics and monitoring
- **[DISTRIBUTED_TRACING_IMPLEMENTATION.md](DISTRIBUTED_TRACING_IMPLEMENTATION.md)** - OpenTelemetry tracing
- **[CELERY_BEAT_IMPLEMENTATION.md](CELERY_BEAT_IMPLEMENTATION.md)** - Scheduled tasks
- **[DLQ_IMPLEMENTATION_SUMMARY.md](DLQ_IMPLEMENTATION_SUMMARY.md)** - Dead Letter Queue implementation
- **[DLQ_USAGE_GUIDE.md](DLQ_USAGE_GUIDE.md)** - Using the DLQ system
- **[BACKUP_IMPLEMENTATION_SUMMARY.md](BACKUP_IMPLEMENTATION_SUMMARY.md)** - Database backup system

### Backup and Recovery

- **[deployment/BACKUP_GUIDE.md](deployment/BACKUP_GUIDE.md)** - Comprehensive backup guide
  - Automated backup setup
  - Manual backup procedures
  - Restore procedures
  - Cloud storage integration

## Specification Documents

Located in `.kiro/specs/notification-microservice/`:

- **requirements.md** - Detailed requirements with EARS patterns
- **design.md** - System architecture and design decisions
- **tasks.md** - Implementation task list

## Configuration

- **[.env.example](.env.example)** - Environment variable template
- **[alembic.ini](alembic.ini)** - Database migration configuration
- **[docker-compose.yml](docker-compose.yml)** - Docker Compose configuration

## For Different Audiences

### Developers

Start with:
1. [README.md](README.md) - Overview and local setup
2. [SETUP_GUIDE.md](SETUP_GUIDE.md) - Detailed development setup
3. [API_DOCUMENTATION.md](API_DOCUMENTATION.md) - API reference
4. [TECH_STACK_REFERENCE.md](TECH_STACK_REFERENCE.md) - Technology details

### DevOps Engineers

Start with:
1. [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) - Production deployment
2. [deployment/README.md](deployment/README.md) - Deployment configurations
3. [deployment/BACKUP_GUIDE.md](deployment/BACKUP_GUIDE.md) - Backup procedures
4. [PROMETHEUS_METRICS_IMPLEMENTATION.md](PROMETHEUS_METRICS_IMPLEMENTATION.md) - Monitoring setup

### API Consumers

Start with:
1. [API_DOCUMENTATION.md](API_DOCUMENTATION.md) - Complete API reference
2. [POSTMAN_SWAGGER_GUIDE.md](POSTMAN_SWAGGER_GUIDE.md) - Interactive testing
3. [openapi.yaml](openapi.yaml) - OpenAPI specification
4. [README.md](README.md) - Service overview and features

### System Administrators

Start with:
1. [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) - Deployment and maintenance
2. [deployment/BACKUP_GUIDE.md](deployment/BACKUP_GUIDE.md) - Backup and recovery
3. [README.md](README.md) - Configuration reference

## Getting Help

### Common Tasks

- **Setting up locally**: [README.md](README.md#installation) → [SETUP_GUIDE.md](SETUP_GUIDE.md)
- **Deploying to production**: [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
- **Using the API**: [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- **Testing with Postman**: [POSTMAN_SWAGGER_GUIDE.md](POSTMAN_SWAGGER_GUIDE.md)
- **Testing with Swagger**: http://localhost:8000/docs
- **Generating client SDKs**: [POSTMAN_SWAGGER_GUIDE.md](POSTMAN_SWAGGER_GUIDE.md#using-the-openapi-specification)
- **Configuring backups**: [deployment/BACKUP_GUIDE.md](deployment/BACKUP_GUIDE.md)
- **Troubleshooting**: [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md#troubleshooting)
- **Understanding metrics**: [PROMETHEUS_METRICS_IMPLEMENTATION.md](PROMETHEUS_METRICS_IMPLEMENTATION.md)
- **Viewing logs**: [LOGGING_IMPLEMENTATION_SUMMARY.md](LOGGING_IMPLEMENTATION_SUMMARY.md)

### Support

For issues or questions:
1. Check the relevant documentation above
2. Review the troubleshooting section in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md#troubleshooting)
3. Check service logs using `journalctl` or Docker logs
4. Contact the development team with error details and `request_id`

## Contributing

When adding new documentation:
1. Update this index with a link to the new document
2. Follow the existing documentation style and format
3. Include practical examples where applicable
4. Keep documentation up-to-date with code changes
