#!/usr/bin/env python3
"""Pull a CI image with bounded retries; never mask a failed download."""
import argparse
import subprocess
import time


def pull_image(image):
    for attempt in range(1, 4):
        print(f"Pulling {image} (attempt {attempt}/3)", flush=True)
        try:
            subprocess.run(["docker", "pull", image], check=True, timeout=120)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            if attempt == 3:
                raise RuntimeError(f"Unable to pull {image} after 3 attempts") from exc
            time.sleep(5 * attempt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    pull_image(parser.parse_args().image)
