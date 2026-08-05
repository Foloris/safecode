.PHONY: test demo-mechanisms
test:
	pytest -q
demo-mechanisms:
	pytest tests/test_mechanism_demo.py -v
