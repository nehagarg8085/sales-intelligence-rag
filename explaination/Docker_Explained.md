# Docker explained through our Sales Intelligence RAG

> **Step 8 companion guide** · Python 3.12 · FastAPI · Chroma · Azure OpenAI
>
> Docker packages and runs our application. Azure OpenAI continues to run in Azure.

![Docker build, runtime, and persistent storage for our Sales Intelligence RAG](docker-rag-diagram.png)

*Keep this Markdown file beside the PNG so the diagram displays in your Markdown viewer. The ZIP contains both, plus an editable SVG version of the diagram.*

## 1. Why are we using Docker?

Our application depends on Python, FastAPI, Chroma, an embedding model, and an Azure client library. A working local virtual environment tells us these pieces work together on our machine. We also need a way to package the application for another machine or a deployment platform.

Docker gives us a packaged runtime that can be built, tested, and deployed. It reduces differences between environments; credentials, network access, persistent storage, and compatible CPU architecture still need configuration.

For this project, we are containerizing a working RAG application. We are not training a new model or moving the Azure model onto our Mac.

## 2. Six terms worth understanding

| Term | Plain-language meaning | Our example |
|---|---|---|
| **Dockerfile** | Instructions for building a package | Start with Python, install dependencies, copy the app |
| **Image** | The built package | `sales-intelligence-rag:local` |
| **Container** | An instance created from an image; it can be running or stopped | The process serving our FastAPI application |
| **Volume** | Storage managed separately from a container's writable layer | The saved Chroma index |
| **Compose** | A tool that reads a configuration file to create and manage containers | Our `compose.yaml` |
| **Docker Engine** | The service that creates and manages containers | Provided locally by Docker Desktop |

A useful analogy: the **Dockerfile is a recipe**, the **image is the prepared package**, and the **running container is that package in use**. A **volume is a separate storage cupboard** that can remain when the container is replaced.

On our Mac, Docker Desktop runs Linux containers through a Linux virtual machine. The Python inside our container is separate from the Python in our Mac's `.venv`.

Official background: [images](https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-an-image/) and [containers](https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-a-container/).

## 3. Read the diagram in three parts

### Build: create the image

`docker compose build` reads our Dockerfile and creates the image. Our image contains:

- Python 3.12 and the Linux runtime files from the base image.
- The Python dependencies from `requirements-docker.txt`.
- Our `app/` code and `evals/` test cases.
- Our synthetic `data/documents/` text files.

The image excludes our Mac's `.venv`, `.env`, existing Chroma database, generated chunks, and reports. The embedding model is downloaded on first use and retained in a volume.

### Run: start an application or a job

The same image can run different commands. Its default command starts FastAPI. We can override that command to run chunking, indexing, or evaluation.

| Command | What starts | When it finishes |
|---|---|---|
| `docker compose run --rm api python -m app.chunker` | A temporary container running the chunker | When chunking completes |
| `docker compose run --rm api python -m app.vector_store index` | A temporary container building the index | When indexing completes |
| `docker compose run --rm api python -m app.evaluate` | A temporary container running evaluations | When the evaluation completes |
| `docker compose up -d api` | The API service container | It stays running until stopped or its process exits |

`api` is the **service name** in our Compose file. It does not mean every command must start the web server. `run` overrides the default command; by default it also does not publish the service's configured ports.

Official references: [one-off commands](https://docs.docker.com/reference/cli/docker/compose/run/) and [starting services](https://docs.docker.com/reference/cli/docker/compose/up/).

### Persist: keep the generated files

The temporary job container can disappear while its output remains in a named volume. The API container mounts the same volume and reads that output.

Example: the chunker writes `chunks.jsonl`; the indexing job reads it; the API later reads the resulting Chroma index. These are different container instances sharing persistent files.

## 4. Where each part of our project runs

| Component | Location | Responsibility |
|---|---|---|
| Browser or terminal | Your Mac | Sends questions to `http://localhost:8000` |
| FastAPI and RAG Python code | Container | Receives requests, retrieves evidence, calls Azure |
| MiniLM embedding model | Executes in the container | Converts document chunks and questions into vectors |
| Chroma library | Executes in the container | Stores/searches the local vector index |
| Chroma database files | Docker volume | Persist the index between container runs |
| Azure OpenAI deployment | Azure | Generates answers; also supports our evaluation judge |
| `.env` | Your project on the Mac | Supplies configuration through Compose at runtime |

**Chroma is currently a library inside our application, not a separate database server container.** This is a single-instance learning setup. Multiple API replicas will need a suitable shared retrieval service or another explicitly designed index architecture.

For one question, the application embeds the question locally, retrieves relevant chunks, and sends the question plus selected evidence to Azure OpenAI. It then checks the citation IDs and returns an answer with source details.

## 5. What the Dockerfile instructions mean

Our existing Dockerfile does not require changes to use this guide.

| Instruction | Meaning in our Dockerfile |
|---|---|
| `FROM python:3.12-slim-bookworm` | Use a Python 3.12 base image with a Debian Linux user-space environment |
| `ENV PYTHONUNBUFFERED=1` | Make Python output visible promptly in logs |
| `WORKDIR /app` | Use `/app` as the working directory inside the image/container |
| `RUN ...` | Execute a command while building the image, such as installing dependencies |
| `COPY ...` | Copy selected local project files into the image |
| `USER appuser` | Run subsequent instructions and the application as the non-root application user |
| `EXPOSE 8000` | Document that the app uses port 8000; it does not publish that port by itself |
| `HEALTHCHECK ...` | Periodically test the running API's `/health` endpoint |
| `CMD [...]` | Set the default command when a container starts |

The startup command is:

```dockerfile
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`app.main:app` points to the FastAPI object named `app` in `app/main.py`.

`0.0.0.0` tells the server to listen on the container's network interfaces. From your Mac, open `http://localhost:8000`, not `http://0.0.0.0:8000`.

**RUN and CMD happen at different times.** The Dockerfile's `RUN python -m pip install ...` installs packages during the build. Its `CMD` starts our API when the container runs.

We copy the dependency file before application code so Docker can reuse the dependency-installation layer when only the application changes. Direct dependencies are pinned to the versions recorded from our working environment. Full dependency locking and base-image digest pinning remain later CI/CD work.

## 6. How Compose connects everything

This is the configuration already introduced in Step 8:

```yaml
services:
  api:
    build:
      context: .
    image: sales-intelligence-rag:local

    ports:
      - "127.0.0.1:8000:8000"

    env_file:
      - .env

    volumes:
      - rag_chunks:/app/data/processed
      - rag_index:/app/data/chroma
      - rag_model_cache:/home/appuser/.cache
      - rag_reports:/app/reports

volumes:
  rag_chunks:
  rag_index:
  rag_model_cache:
  rag_reports:
```

### Ports: your Mac to the container

The mapping `127.0.0.1:8000:8000` means:

| Part | Meaning |
|---|---|
| `127.0.0.1` | Publish on the Mac's loopback interface |
| First `8000` | The port you connect to on the Mac |
| Second `8000` | The port FastAPI listens on inside the container |

If another application occupies the Mac's port 8000, stop that application or change the mapping to `127.0.0.1:8001:8000` and open `http://localhost:8001`. The internal FastAPI port remains 8000.

### Environment: configuration at startup

Compose reads `.env` and places its values into the container's environment. Our Python code reads those variables. The `.env` file itself is not copied into the image.

Our `.dockerignore` excludes `.env` and other local/generated files from the build context. `.gitignore` controls Git; `.dockerignore` controls Docker's build context. They serve different tools.

### Volumes: paths visible to our Python code

| Volume | Container path | Contents |
|---|---|---|
| `rag_chunks` | `/app/data/processed` | `chunks.jsonl` |
| `rag_index` | `/app/data/chroma` | Chroma database and index files |
| `rag_model_cache` | `/home/appuser/.cache` | Downloaded embedding-model files |
| `rag_reports` | `/app/reports` | Evaluation reports |

On Docker Desktop, these named volumes are managed in Docker's Linux environment. They are not the same as your project's local `data/chroma` or `reports` directories. Compose normally prefixes their actual names with its project name.

The paths above work because our Python modules calculate the project root relative to their files. Inside the container, that root is `/app`.

References: [Compose service configuration](https://docs.docker.com/reference/compose-file/services/), [build context and ignore files](https://docs.docker.com/build/concepts/context/), and [volumes](https://docs.docker.com/engine/storage/volumes/).

## 7. The first run, in order

Run these commands from the root of `sales-intelligence-rag`, where `compose.yaml` lives. The Dockerfile, dependency file, application, synthetic documents, evaluation cases, and configured `.env` should already exist from Step 8.

**1. Confirm the engine is running.**

```bash
docker version
docker compose version
```

`docker version` should show both Client and Server details. Having the command installed is not enough; Docker Desktop's engine must also be running.

**2. Build the application image.**

```bash
docker compose build
```

This installs dependencies and packages our application. It does not create the vector index or call Azure OpenAI.

**3. Create chunks.**

```bash
docker compose run --rm api python -m app.chunker
```

**4. Build the search index.**

```bash
docker compose run --rm api python -m app.vector_store index
```

The first run downloads the embedding model. Its cached files survive subsequent container replacement, although each new Python process still needs to load the model into memory.

**5. Run the basic evaluation.**

```bash
docker compose run --rm api python -m app.evaluate
echo $?
```

Read the exit code immediately after evaluation: `0` means all cases passed, `1` means a case failed, and `2` means setup failed. Generation and judge calls consume Azure tokens. Investigate failures before treating the image as validated.

**6. Start the API after successful evaluation.**

```bash
docker compose up -d api
docker compose ps
```

**7. Check the API.**

```bash
curl --fail-with-body http://localhost:8000/health
```

Open [the local API documentation](http://localhost:8000/docs), or ask a question:

```bash
curl --fail-with-body \
  -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What feature did Orion participant P01 request, and why?",
    "top_k": 3
  }'
```

`/health` verifies that the API responds. A successful `/ask` request additionally exercises embeddings, retrieval, Azure access, and answer generation. Our current health check is not a full readiness or answer-quality test.

## 8. What survives stopping or replacing a container?

| Action | Application process | Existing container writable files | Named-volume data |
|---|---|---|---|
| `docker compose stop api` | Stops | Remain in that container | Remain |
| `docker compose restart api` | Stops and starts | Remain in that container | Remain |
| `docker compose down` | Stops; service container is removed | Removed with the container | Remain by default |
| `docker compose build` | Does not itself replace the running process | Running container remains unchanged | Remain |
| Recreate using the rebuilt image | Runs the updated application | Fresh container writable layer | Existing volumes are reattached |

`--rm` removes the one-off job container when it exits; it does not remove our named volumes. Explicitly deleting volumes, including using `docker compose down -v`, removes their stored data. That is not needed in our ordinary workflow.

Saved local volumes are not backups and are not automatically transferred to Azure when an image is deployed.

## 9. Everyday commands

| Goal | Command |
|---|---|
| See service status | `docker compose ps` |
| Follow API logs | `docker compose logs -f api` |
| Stop the API | `docker compose stop api` |
| Start an existing stopped service container | `docker compose start api` |
| Build a new image after edits | `docker compose build` |
| Create/start the service using its current configuration and image | `docker compose up -d api` |
| See Docker-managed volumes | `docker volume ls` |

Pressing `Ctrl+C` while following logs stops the log viewer, not the background API container.

### After changing Python code

Our setup copies code into the image; it does not use a live source-code mount. Rebuild the image, run the appropriate checks, and recreate the API. A simple `restart` does not copy new source code into an existing container.

### After changing documents

Stop the API while updating its local index. Our synthetic documents are also copied into the image, so the sequence is:

```bash
docker compose stop api
docker compose build
docker compose run --rm api python -m app.chunker
docker compose run --rm api python -m app.vector_store index
docker compose run --rm api python -m app.evaluate
```

If evaluation passes:

```bash
docker compose up -d api
```

### After changing `.env`

Recreate the API to read the updated environment:

```bash
docker compose up -d --force-recreate api
```

### Copy an evaluation report to the Mac

With the API container running:

```bash
mkdir -p reports
docker compose cp api:/app/reports/evaluation.json ./reports/container-evaluation.json
```

The evaluation job and API mount the same report volume, so the API container can expose the report for copying even though the job container has been removed.

## 10. Common questions and fixes

| What you see | What it usually means | Next action |
|---|---|---|
| `docker: command not found` | The CLI is absent or not on PATH | Complete Docker Desktop installation and reopen Terminal |
| Cannot connect to the Docker daemon | The CLI cannot reach the engine | Open Docker Desktop and wait for it to start |
| Port 8000 is already allocated | Another process uses the host port | Stop local Uvicorn or change the host-side port mapping |
| Image builds but `/ask` fails | Build success did not verify runtime dependencies or services | Read API logs; check indexing and Azure configuration |
| No indexed chunks | The mounted index has not been populated | Run chunking, then indexing |
| First indexing run is slow | Packages/model files may need downloading; embeddings must be computed | Read the progress output and allow the download to finish |
| Local code edits are not visible | The container still uses copied code from an earlier image | Rebuild and run `docker compose up -d api` |
| Report missing from the local project | It was written into a Docker volume | Copy it with `docker compose cp` |

**Does Docker replace `.venv`?** Inside the container we use its own Python environment. Your Mac's virtual environment remains useful for local development; it is excluded from the image.

**Does Docker make the AI smarter?** It packages the application. Retrieval quality, prompts, evidence, and model behavior still determine answer quality.

**Does `up` create our index?** Not in our configuration. It starts FastAPI. We explicitly run chunking and indexing beforehand.

**Do all agents need separate containers later?** No. Multiple agents can run in one Python application and one container. Separate services are useful only when their operational requirements justify them.

## 11. How this connects to the next stages

We now have a packaged application and commands that can run consistently inside it. Later, CI/CD can build an image, run tests, enforce a quality gate, and publish the approved image for deployment.

Before production scaling, we will address shared retrieval storage, data ingestion outside the application image, cloud secret management, readiness checks, dependency/image locking, and monitoring. Our current local volumes and embedded synthetic documents are learning choices.

Our agreed learning order is Docker, CI/CD and deployment, monitoring, then a practical revisit of production RAG evaluation. Multi-agent orchestration can be evaluated against this working baseline afterward.

## Completion check

- [ ] Docker Engine is running.
- [ ] The application image builds.
- [ ] Chunking and indexing finish inside Docker.
- [ ] The basic evaluation passes.
- [ ] The container's `/health` endpoint responds.
- [ ] `/ask` returns an answer with source details.
- [ ] I can explain why the image, container, and volumes are different.

*This document describes our intended Step 8 setup. It does not certify a successful build on your machine; the completion checks above provide that verification.*

## Official references

- [Docker images](https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-an-image/)
- [Docker containers](https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-a-container/)
- [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/)
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/)
- [Build context and `.dockerignore`](https://docs.docker.com/build/concepts/context/)
- [Compose service configuration](https://docs.docker.com/reference/compose-file/services/)
- [Named volumes](https://docs.docker.com/engine/storage/volumes/)
- [`docker compose run`](https://docs.docker.com/reference/cli/docker/compose/run/)
- [`docker compose up`](https://docs.docker.com/reference/cli/docker/compose/up/)
- [`docker compose cp`](https://docs.docker.com/reference/cli/docker/compose/cp/)

Prepared for the Sales Intelligence RAG learning project · 1 October 2026
