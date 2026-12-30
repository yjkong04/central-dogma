# `sam build` runs this for the dispatcher Lambda (BuildMethod in deploy/template.yaml).
# SAM would otherwise install all of requirements.txt and copy the whole repo. That can pass
# Lambda's 250 MB limit, and some of those packages have no build for the Lambda runtime.
# A module that worker/dispatcher.py starts importing has to be added to the cp lines.
build-DispatcherFunction:
	python3 -m pip install --no-cache-dir -r requirements-dispatcher.txt --target "$(ARTIFACTS_DIR)" \
		--platform manylinux2014_x86_64 --implementation cp --python-version 3.11 --abi cp311 --only-binary=:all:
	mkdir -p "$(ARTIFACTS_DIR)/api" "$(ARTIFACTS_DIR)/worker"
	cp api/__init__.py api/config.py api/status_store.py "$(ARTIFACTS_DIR)/api/"
	cp worker/__init__.py worker/dispatcher.py worker/plan_batch.py "$(ARTIFACTS_DIR)/worker/"
