# Deployment Guide: Document Intelligence Layout → Markdown

This guide covers deploying the Document Intelligence Layout 4.0 container and client services to production.

## Prerequisites

- Docker Engine 20.10+ or Docker Desktop
- Docker Compose 2.0+
- Azure Document Intelligence credentials (endpoint and API key)
- Minimum 4GB RAM available for the Layout container
- Port availability: 5000 (Layout service), 8501 (Streamlit UI)

## Environment Configuration

### 1. Create `.env` file

Copy the template and fill in your Azure credentials:

```bash
cp .env.example .env
```

Edit `.env` with your values:

```env
# Azure Document Intelligence credentials
BILLING_ENDPOINT=https://<region>.api.cognitive.microsoft.com/
DI_KEY=<your-api-key>

# Optional: customize API version and model
DI_API_VERSION=2024-11-30
DI_MODEL_ID=prebuilt-layout
```

> **Security**: Never commit `.env` to version control. It's already in `.gitignore`.

## Deployment Options

### Option 1: Full Stack Deployment (Recommended)

Deploy all services (Layout container, Client, UI):

```bash
# Build and start all services
docker compose up -d

# View logs
docker compose logs -f

# Check service health
docker compose ps
```

Services will be available at:
- **Layout API**: http://localhost:5000
- **Streamlit UI**: http://localhost:8501

### Option 2: Layout Container Only

For API-only deployments:

```bash
docker compose up -d layout
docker logs -f di-layout
```

Test the service:

```bash
curl http://localhost:5000/status
```

### Option 3: Custom Deployment

Modify `compose.yaml` before deploying:

```yaml
# Example: Change port mappings
services:
  layout:
    ports:
      - "5000:5000"  # Change first number for external port
  ui:
    ports:
      - "8501:8501"
```

Then deploy:

```bash
docker compose up -d
```

## Document Processing Workflows

### Using the Web UI (Easiest)

1. Navigate to http://localhost:8501
2. Upload a document (PDF, JPG, PNG, DOCX, etc.)
3. Click **⚙️ Convert to Markdown**
4. Preview the result
5. Download the Markdown file

Outputs are saved to `./data/jobs/<job-id>/output/`

### Using the CLI Client

Process documents from the command line:

```bash
# Single file
docker compose run --rm client \
  --file /data/input/sample.pdf \
  --out-md /data/output/sample.md

# Batch processing (example script below)
for file in ./data/input/*; do
  filename=$(basename "$file")
  docker compose run --rm client \
    --file "/data/input/$filename" \
    --out-md "/data/output/${filename%.*}.md"
done
```

### Using the REST API Directly

```bash
# 1. Submit document for analysis
curl -X POST http://localhost:5000/documentintelligence/documentModels/prebuilt-layout:analyze \
  -H "Content-Type: application/pdf" \
  -H "Accept: application/json" \
  --data-binary @sample.pdf

# Returns: {"operationLocation": "http://localhost:5000/documentintelligence/analyzeResults/<op-id>"}

# 2. Poll for results
curl http://localhost:5000/documentintelligence/analyzeResults/<op-id>
```

## Monitoring and Logs

### View service logs

```bash
# All services
docker compose logs -f

# Specific service
docker compose logs -f layout
docker compose logs -f client
docker compose logs -f ui
```

### Service health checks

```bash
# Layout container status
docker compose ps di-layout

# View container resource usage
docker stats di-layout di-layout-ui di-layout-client
```

## Cleanup and Maintenance

### Remove processed jobs

```bash
# Via UI: Click "🧹 Clear current job" or "🔥 Clear ALL jobs"

# Via CLI:
docker compose run --rm client --help  # Shows available options
```

### Stop all services

```bash
docker compose down
```

### Complete cleanup (removes volumes and data)

```bash
docker compose down -v
rm -rf data/jobs/*  # Remove job history
```

## Production Considerations

### 1. Resource Management

The Layout container is memory-intensive. Allocate sufficient resources:

```yaml
# Add to compose.yaml under layout service:
deploy:
  resources:
    limits:
      memory: 4G
    reservations:
      memory: 2G
```

### 2. Persistence

Job data is stored in `./data/jobs/`. For production:

```bash
# Use a named volume
docker compose run --rm client \
  -v di-jobs:/data/jobs \
  --file /data/jobs/<job-id>/input/doc.pdf
```

### 3. Authentication

If exposing the UI or API publicly:

```yaml
# Add reverse proxy (nginx) in compose.yaml
nginx:
  image: nginx:latest
  ports:
    - "80:80"
    - "443:443"
  volumes:
    - ./nginx.conf:/etc/nginx/nginx.conf
    - ./ssl:/etc/nginx/ssl  # SSL certificates
  depends_on:
    - ui
```

### 4. Rate Limiting

Document Intelligence has API limits. Monitor usage:

- Check Azure Portal for quota usage
- Implement request queuing in production
- Consider [Azure Queue Storage](https://learn.microsoft.com/en-us/azure/storage/queues/) for batch jobs

## Troubleshooting

### Container won't start

```bash
# Check credentials in .env
docker compose logs -f layout

# Verify billing endpoint format
# Should be: https://<region>.api.cognitive.microsoft.com/
```

### Analysis returns empty content

```bash
# Verify API version support
# Current: api-version=2024-11-30
# Check if your endpoint supports markdown output

curl http://localhost:5000/documentintelligence/documentModels/prebuilt-layout:analyze?api-version=2024-11-30
```

### Port already in use

```bash
# Change port in compose.yaml or stop conflicting service
docker compose down
lsof -i :5000  # Find service using port 5000
```

### Out of memory

```bash
# Increase Docker memory allocation
# Docker Desktop: Settings → Resources → Memory slider

# Or limit the container in compose.yaml
docker update --memory 4g di-layout
```

## Performance Optimization

| Document Type | Typical Processing Time |
|---|---|
| Single-page PDF | 5-15 seconds |
| Multi-page document (10 pages) | 30-60 seconds |
| High-resolution images | 20-40 seconds |
| Complex tables | +10-20 seconds |

**Tips for faster processing:**
- Compress images before upload
- Reduce PDF resolution if possible
- Process documents sequentially (avoid overloading)

## Security Checklist

- [ ] `.env` file not committed to git
- [ ] API key rotated regularly
- [ ] SSL/TLS enabled for public deployments
- [ ] Network access restricted to trusted IPs
- [ ] Regular backups of output markdown files
- [ ] Logs monitored for errors and rate limits

## Support and Documentation

- [Azure Document Intelligence API Reference](https://learn.microsoft.com/en-us/rest/api/aiservices/operation-groups?view=rest-aiservices-2024-11-30)
- [Layout 4.0 Model Documentation](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept-layout)
- [Docker Compose Reference](https://docs.docker.com/compose/compose-file/)

---

**Last updated**: 2024
**Project**: [doct2markdown](https://github.com/eduardplesu/doct2markdown)