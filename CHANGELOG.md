# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Security
- Pillow 10.4.0 → 13.0.0, which fixes critical and high advisories in the image decoders. requests 2.32.5 → 2.33.0, python-dotenv 1.0.1 → 1.2.2 (#15).
- Images from third-party sites are opened only as JPEG, PNG, WEBP or GIF, up to 25 megapixels and 10 MB. A bad or oversized image falls back to the default colors instead of stopping the pipeline (#15).
- Pages are downloaded up to 5 MB and images up to 10 MB (#15).
- Remotion dependencies are installed from a regenerated lock file with `npm ci`, so builds are reproducible (#15).
- A workflow builds the Docker image on GitHub, runs the tests inside it and checks that Ghostscript is not installed (#15).
- Security policy, private vulnerability reporting and weekly Dependabot updates (#9).
- Remotion 4.0.469 → 4.0.550 and a semver 7.8.6 override, which close the last Dependabot alerts. The image workflow renders test frames to check that the video output does not change (#21).

### Fixed
- The before/after labels of the feature infographic showed `\U274C BEFORE` and `\U2705 AFTER` instead of the ❌ and ✅ emoji. The escapes were written as JSX text, which is not unescaped.
- Product images of physical products are now saved. `scraper.py` used `urlparse` without importing it, so this step always failed silently and no product image was ever downloaded. This is new behavior: check the first videos of physical products (#15).

### Removed
- lxml, which nothing imported (#15).
- `@giphy/js-fetch-api` and `@giphy/react-components`, which nothing imported (#21).
