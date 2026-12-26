# Claude instructions

Follow the [repository rules](AGENTS.md).

The contract is the set of `spec/*.blastospec` files listed in the [BlastoSpec index](spec/README.md). Each file covers one decision and needs a runner in [tests/specs.py](tests/specs.py). Start with the file for the behavior you are changing, such as [spec/install-guard.blastospec](spec/install-guard.blastospec) for the virtual disk guard.

[blastospec.enforcement.json](blastospec.enforcement.json) makes route coverage and spec pointers required in CI. Run the same checks locally:

```sh
python3 scripts/test_blastospec_coverage.py
python3 scripts/blastospec_coverage.py
```

These checks do not measure behavior. Run `scripts/check` for that.
