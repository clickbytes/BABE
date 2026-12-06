# Bootstrap provenance

Source: https://github.com/clickbytes/research-boilerplate/tree/46b32b1e66b7038e2e21b73ff17499fa5d5053d6

This draft imports the upstream framework, its Python tools, tests, licences, agent instructions and workflow definitions. The project initialization transformations follow init.py: rename project, remove worked example records and files, reset to unreleased 0.1.0. The draft uses the GitHub author handle clickbytes pending confirmation of citation metadata. The first technical commit on main is only an empty-repository bootstrap; no research release is claimed.

The repository connector cannot execute local Python; generated views were reconstructed programmatically using the upstream generator's output rules. Official python build.py --check and python build.py --test must be run before release, and any mismatch corrected with the upstream generator. The framework should remain the authority. The draft branch must not be merged as a release until Q-0001 is resolved and the iteration closed, the author approves, and checks pass.

2026-12-06: `python build.py --check` and `python build.py --test` were run locally and in the continuous integration on `version/0.1`, and pass. The generated views are what the generator produces.
