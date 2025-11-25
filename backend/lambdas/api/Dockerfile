FROM public.ecr.aws/lambda/python:3.12

WORKDIR ${LAMBDA_TASK_ROOT}

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the optimizer package
COPY optimizer/ /opt/optimizer/

# Copy API code
COPY api/ ${LAMBDA_TASK_ROOT}/

ENV PYTHONPATH="/opt/optimizer/src:${PYTHONPATH}"

CMD ["app.handler"]

