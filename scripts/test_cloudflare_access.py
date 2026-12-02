"""Safely verify Cloudflare Access service-token authentication for the dev API."""

import argparse
import getpass
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_URL = "https://ecargo-api-dev.kegong.dev/health"


class NoRedirectHandler(HTTPRedirectHandler):
    """Prevent service-token headers from being forwarded through redirects."""

    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


def request_status(headers: dict[str, str] | None = None) -> tuple[int, bool]:
    request_headers = {"User-Agent": "E-CARGO-RAG-Access-Check/1.0"}
    request_headers.update(headers or {})
    request = Request(API_URL, headers=request_headers, method="GET")
    opener = build_opener(NoRedirectHandler)
    try:
        with opener.open(request, timeout=20) as response:
            body = response.read(64 * 1024)
            healthy = False
            if response.status == 200:
                try:
                    payload = json.loads(body)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = None
                healthy = isinstance(payload, dict) and payload.get("status") == "healthy"
            return response.status, healthy
    except HTTPError as error:
        # Do not read or print an Access error page or any response content.
        return error.code, False
    except URLError as error:
        raise RuntimeError(f"Network request failed ({type(error.reason).__name__}).") from None
    except TimeoutError:
        raise RuntimeError("Network request timed out.") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--anonymous-only",
        action="store_true",
        help="Test only that requests without Service Token headers are denied.",
    )
    args = parser.parse_args()

    try:
        status, _ = request_status()
    except RuntimeError as error:
        print(f"Anonymous request: ERROR — {error}")
        return 2
    print(f"Anonymous request: HTTP {status} ({'PASS' if status == 401 else 'FAIL'})")
    if status != 401 or args.anonymous_only:
        return 0 if status == 401 else 1

    if not sys.stdin.isatty():
        print("Credential tests: BLOCKED — run this command in an interactive terminal.")
        return 2

    client_id = input("Service Token Client ID: ").strip()
    client_secret = getpass.getpass("Service Token Client Secret (hidden): ")
    if not client_id or not client_secret:
        print("Credential tests: BLOCKED — both credential fields are required.")
        return 2

    headers = {
        "CF-Access-Client-Id": client_id,
        "CF-Access-Client-Secret": client_secret,
    }
    invalid_headers = {**headers, "CF-Access-Client-Secret": f"{client_secret}.invalid"}
    try:
        invalid_status, _ = request_status(invalid_headers)
        print(
            f"Invalid Service Token: HTTP {invalid_status} "
            f"({'PASS' if invalid_status in (401, 403) else 'FAIL'})"
        )
        valid_status, healthy = request_status(headers)
        valid_passed = valid_status == 200 and healthy
        print(
            f"Valid Service Token: HTTP {valid_status}; "
            f"health={'healthy' if healthy else 'unverified'} "
            f"({'PASS' if valid_passed else 'FAIL'})"
        )
    except RuntimeError as error:
        print(f"Credential tests: ERROR — {error}")
        return 2
    finally:
        # Python cannot guarantee memory zeroization, but credentials are never persisted.
        client_id = ""
        client_secret = ""
        headers.clear()
        invalid_headers.clear()

    return 0 if invalid_status in (401, 403) and valid_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
