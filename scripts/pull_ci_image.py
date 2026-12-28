#!/usr/bin/env python3
"""Pull a CI image with bounded retries; never mask a failed download."""
import argparse
import subprocess
import time

# Pauses between attempts. Registry throttling (public.ecr.aws) can last longer than a
# few seconds: three attempts within 15 s failed intermittently in PR Database.
BACKOFF = (10, 20, 40, 60, 60)
ATTEMPTS = len(BACKOFF) + 1


def pull_image(image):
    for attempt in range(1, ATTEMPTS + 1):
        print(f"Pulling {image} (attempt {attempt}/{ATTEMPTS})", flush=True)
        try:
            subprocess.run(["docker", "pull", image], check=True, timeout=120)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            if attempt == ATTEMPTS:
                raise RuntimeError(f"Unable to pull {image} after {ATTEMPTS} attempts") from exc
            time.sleep(BACKOFF[attempt - 1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    pull_image(parser.parse_args().image)
