# Releasing

Releases are tag-driven and published from GitHub Actions. No PyPI token is stored: the publish
job uses Trusted Publishing (OIDC) with the `pypi` environment.

## Checklist

1. Bump `version` in `pyproject.toml`, update `CHANGELOG.md`, and merge the pull request.
2. Confirm that `main` is green.
3. Tag the release and push it:

   ```bash
   git tag -a v0.1.2 -m "v0.1.2"
   git push origin v0.1.2
   ```

4. The tag workflow runs the tests, builds, publishes to PyPI, creates the GitHub Release, and
   mirrors the tag to the private read-only GitLab mirror when that mirror is enabled.
5. Verify the PyPI page and a clean install:

   ```bash
   uv venv /tmp/pg-verify
   uv pip install --python /tmp/pg-verify/bin/python pyinfra-gitlab-kit==0.1.2
   /tmp/pg-verify/bin/python -c "import pyinfra_gitlab_kit; print('ok')"
   ```

## Rules

- Never re-tag a published version: PyPI cannot overwrite it. If an artifact is wrong, yank the
  version and release the next patch.
- A re-run of the same tag is safe: the PyPI publish uses `skip-existing`, and the GitHub Release
  upload uses `--clobber`.
- The mirror is controlled by the `ENABLE_GITLAB_MIRROR` repository variable. Its URL and token
  live in the repository secrets `GITLAB_MIRROR_URL` and `GITLAB_MIRROR_TOKEN`, never in the tree.
