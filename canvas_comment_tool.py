#!/usr/bin/env python3
"""
Canvas assignment comment finder/exporter/deleter.

Required environment variables (typically in .env):
- CANVAS_BASE_URL
- CANVAS_API_TOKEN
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import requests
except ImportError as exc:  # pragma: no cover - simple dependency guard
    raise SystemExit(
        "Missing dependency: requests. Install with: pip install requests"
    ) from exc


LINK_REL_RE = re.compile(r'<([^>]+)>\s*;\s*rel="([^"]+)"')


def load_dotenv(path: str) -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def author_matches(query: str, author_name: str) -> bool:
    normalized_query = normalize_whitespace(query).lower()
    normalized_author = normalize_whitespace(author_name).lower()
    return normalized_query in normalized_author


def get_next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for match in LINK_REL_RE.finditer(link_header):
        if match.group(2) == "next":
            return match.group(1)
    return None


class CanvasClient:
    def __init__(self, base_url: str, api_token: str, timeout_seconds: int = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Accept": "application/json",
            }
        )

    def _build_url(self, path_or_url: str) -> str:
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            return path_or_url
        return f"{self.base_url}/{path_or_url.lstrip('/')}"

    def _request(self, method: str, path_or_url: str, **kwargs: Any) -> requests.Response:
        response = self.session.request(
            method,
            self._build_url(path_or_url),
            timeout=self.timeout_seconds,
            **kwargs,
        )
        response.raise_for_status()
        return response

    def get_paginated(self, path: str, params: list[tuple[str, str]] | None = None) -> list[dict[str, Any]]:
        next_url: str | None = self._build_url(path)
        first_request = True
        items: list[dict[str, Any]] = []

        while next_url:
            response = self._request(
                "GET",
                next_url,
                params=params if first_request else None,
            )
            payload = response.json()
            if not isinstance(payload, list):
                raise RuntimeError("Canvas API returned non-list payload for paginated endpoint.")
            items.extend(payload)
            next_url = get_next_link(response.headers.get("Link"))
            first_request = False

        return items

    def delete_comment(
        self,
        course_id: int,
        assignment_id: int,
        submission_user_id: int,
        comment_id: int,
    ) -> None:
        path = (
            f"/api/v1/courses/{course_id}/assignments/{assignment_id}"
            f"/submissions/{submission_user_id}/comments/{comment_id}"
        )
        self._request("DELETE", path)


def fetch_submissions_with_comments(
    client: CanvasClient, course_id: int, assignment_id: int
) -> list[dict[str, Any]]:
    path = f"/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions"
    params = [
        ("include[]", "submission_comments"),
        ("include[]", "user"),
        ("per_page", "100"),
    ]
    return client.get_paginated(path=path, params=params)


def find_matching_comments(
    submissions: list[dict[str, Any]], author_query: str
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []

    for submission in submissions:
        submission_user_id = submission.get("user_id")
        user = submission.get("user") or {}
        student_name = user.get("name") or f"user_id:{submission_user_id}"
        grade = submission.get("grade")

        for comment in submission.get("submission_comments") or []:
            author_name = comment.get("author_name") or ""
            if not author_matches(author_query, author_name):
                continue

            matches.append(
                {
                    "student": student_name,
                    "grade": grade,
                    "comment": comment.get("comment") or "",
                    "author_name": author_name,
                    "comment_id": comment.get("id"),
                    "submission_user_id": submission_user_id,
                    "comment_created_at": comment.get("created_at"),
                }
            )

    return matches


def timestamped_csv_path(course_id: int, assignment_id: int) -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"canvas_comments_{course_id}_{assignment_id}_{ts}.csv"


def export_matches_to_csv(matches: list[dict[str, Any]], output_path: str) -> str:
    fields = [
        "student",
        "grade",
        "comment",
        "author_name",
        "comment_created_at",
        "submission_user_id",
        "comment_id",
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(matches)
    return output_path


def print_matches(matches: list[dict[str, Any]]) -> None:
    for idx, match in enumerate(matches, start=1):
        preview = (match["comment"] or "").replace("\n", " ").strip()
        if len(preview) > 120:
            preview = preview[:117] + "..."
        print(
            f"[{idx}] student={match['student']} | grade={match['grade']} | "
            f"author={match['author_name']} | comment_id={match['comment_id']} | "
            f"created_at={match['comment_created_at']}\n    comment={preview}"
        )


def build_delete_plan(
    matches: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    plan: list[dict[str, Any]] = []
    missing_identifier_count = 0

    for match in matches:
        comment_id = match.get("comment_id")
        submission_user_id = match.get("submission_user_id")
        if comment_id is None or submission_user_id is None:
            missing_identifier_count += 1
            continue

        plan.append(
            {
                "comment_id": int(comment_id),
                "submission_user_id": int(submission_user_id),
                "student": match.get("student"),
                "author_name": match.get("author_name"),
            }
        )

    return plan, missing_identifier_count


def print_delete_test_report(
    delete_plan: list[dict[str, Any]], missing_identifier_count: int
) -> None:
    print("Delete test mode report:")
    print(
        f"Would delete {len(delete_plan)} comments. "
        f"Would skip {missing_identifier_count} due to missing identifiers."
    )
    for idx, item in enumerate(delete_plan, start=1):
        print(
            f"[{idx}] submission_user_id={item['submission_user_id']} | "
            f"comment_id={item['comment_id']} | student={item['student']} | "
            f"author={item['author_name']}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Find Canvas submission comments by author, optionally export to CSV and/or delete them."
        )
    )
    parser.add_argument("--course-id", type=int, required=True, help="Canvas course ID")
    parser.add_argument(
        "--assignment-id", type=int, required=True, help="Canvas assignment ID"
    )
    parser.add_argument(
        "--author",
        required=True,
        help="Author name to match (case-insensitive substring match)",
    )
    parser.add_argument(
        "--export-csv",
        action="store_true",
        help="Export matching comments to a timestamped CSV file",
    )
    parser.add_argument(
        "--output",
        help="Optional output CSV path. If omitted, a timestamped filename is generated.",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Delete all matched comments from Canvas",
    )
    parser.add_argument(
        "--delete-test-mode",
        action="store_true",
        help="Dry run for delete: report what would be deleted without deleting",
    )
    parser.add_argument(
        "--confirm-delete",
        action="store_true",
        help="Required with --delete to prevent accidental removal",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to .env file (default: .env)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="HTTP timeout in seconds (default: 30)",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.delete and args.delete_test_mode:
        parser.error("--delete and --delete-test-mode are mutually exclusive")

    if args.delete and not args.confirm_delete:
        parser.error("--delete requires --confirm-delete")

    load_dotenv(args.env_file)
    base_url = os.getenv("CANVAS_BASE_URL")
    api_token = os.getenv("CANVAS_API_TOKEN")

    if not base_url or not api_token:
        print(
            "Missing CANVAS_BASE_URL and/or CANVAS_API_TOKEN. "
            "Set them in environment or in .env.",
            file=sys.stderr,
        )
        return 1

    client = CanvasClient(base_url=base_url, api_token=api_token, timeout_seconds=args.timeout)

    try:
        submissions = fetch_submissions_with_comments(
            client=client,
            course_id=args.course_id,
            assignment_id=args.assignment_id,
        )
    except requests.RequestException as exc:
        print(f"Canvas API request failed while fetching submissions: {exc}", file=sys.stderr)
        return 1

    matches = find_matching_comments(submissions=submissions, author_query=args.author)
    print(
        f"Scanned {len(submissions)} submissions. "
        f"Found {len(matches)} comments matching author query '{args.author}'."
    )
    if matches:
        print_matches(matches)
    else:
        return 0

    if args.export_csv:
        output_path = args.output or timestamped_csv_path(args.course_id, args.assignment_id)
        export_matches_to_csv(matches, output_path)
        print(f"Exported CSV: {output_path}")

    delete_plan, missing_identifier_count = build_delete_plan(matches)

    if args.delete_test_mode:
        print_delete_test_report(
            delete_plan=delete_plan,
            missing_identifier_count=missing_identifier_count,
        )

    if args.delete:
        deleted = 0
        failures = missing_identifier_count
        for item in delete_plan:
            try:
                client.delete_comment(
                    course_id=args.course_id,
                    assignment_id=args.assignment_id,
                    submission_user_id=item["submission_user_id"],
                    comment_id=item["comment_id"],
                )
                deleted += 1
            except requests.RequestException as exc:
                failures += 1
                print(
                    f"Failed to delete comment_id={item['comment_id']} "
                    f"(submission_user_id={item['submission_user_id']}): {exc}",
                    file=sys.stderr,
                )
        print(f"Delete complete. Deleted={deleted}, failed={failures}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
