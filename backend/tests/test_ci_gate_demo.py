def test_deliberately_failing() -> None:
    # Throwaway PR to prove CI blocks merging. This PR is never merged.
    assert 1 + 1 == 3
