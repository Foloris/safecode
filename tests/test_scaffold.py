def test_package_importable():
    import safecode_harness

    assert safecode_harness.__version__ == "0.1.0"
