# Contributing

1. Discuss protocol or compatibility changes in an issue first.
2. Create a focused branch and use Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`).
3. Add or update tests for behavior changes and update the OpenAPI contract and documentation.
4. Run `python -m unittest discover -s tests -v`, Python compilation, and Android build checks when relevant.
5. Submit a pull request with test results, compatibility impact, and screenshots for UI changes.

Do not commit tokens, logs, signing keys, generated caches, local SDKs, or DSH account data. Source contributions are licensed under Apache-2.0. Review and CI are required before merge.
