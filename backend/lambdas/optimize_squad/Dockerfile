FROM public.ecr.aws/lambda/python:3.12

WORKDIR ${LAMBDA_TASK_ROOT}

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the optimizer package
COPY optimizer/ /opt/optimizer/

ENV PYTHONPATH="/opt/optimizer/src:${PYTHONPATH}"

COPY app.py ${LAMBDA_TASK_ROOT}/

CMD ["app.lambda_handler"]