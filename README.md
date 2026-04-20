# Canvas Assignment Comment Tool

A Python CLI utility to find, export, and optionally delete Canvas submission comments for a specific course assignment.

## What It Does

- Reads Canvas credentials from a local `.env` file.
- Fetches all submissions for a target assignment (with API pagination).
- Finds submission comments by author name using case-insensitive substring matching.
- Exports matched rows to a timestamped CSV.
- Supports delete dry-run mode (`--delete-test-mode`) before any live deletion.
- Deletes matched comments when explicitly requested with safety confirmation flags.

## Requirements

- Python 3.10+
- Canvas API token that can read course submissions and comments.
- Canvas API token that can delete submission comments (only needed for live delete mode).

## Setup

1. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies:

```powershell
pip install -r requirements.txt
```

3. Configure environment values:

```powershell
Copy-Item .env.example .env
```

4. Edit `.env`:

```dotenv
CANVAS_BASE_URL=https://yourinstitution.instructure.com
CANVAS_API_TOKEN=your_canvas_api_token_here
```

## Usage

Run from the project root:

```powershell
python .\canvas_comment_tool.py --course-id <COURSE_ID> --assignment-id <ASSIGNMENT_ID> --author "<AUTHOR_NAME>"
```

Example:

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster"
```

## Common Commands

Search only:

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster"
```

Search and export CSV:

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster" --export-csv
```

Search and export to a chosen file:

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster" --export-csv --output .\jack_foster_comments.csv
```

Delete dry-run (recommended first):

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster" --delete-test-mode
```

Live deletion:

```powershell
python .\canvas_comment_tool.py --course-id 87319 --assignment-id 317141 --author "Jack Foster" --delete --confirm-delete
```

## CLI Arguments

- `--course-id` (required): Canvas course ID.
- `--assignment-id` (required): Canvas assignment ID.
- `--author` (required): Case-insensitive substring used to match `author_name`.
- `--export-csv`: Export matched rows to CSV.
- `--output`: Optional explicit CSV output path.
- `--delete`: Perform live deletion of matched comments.
- `--delete-test-mode`: Report what would be deleted, without deleting.
- `--confirm-delete`: Required safety flag when using `--delete`.
- `--env-file`: Path to env file (default: `.env`).
- `--timeout`: HTTP timeout in seconds (default: `30`).

## CSV Output

When `--export-csv` is set without `--output`, the tool writes:

`canvas_comments_<course_id>_<assignment_id>_<YYYYMMDD_HHMMSS>.csv`

CSV columns:

- `student`
- `grade`
- `comment`
- `author_name`
- `comment_created_at`
- `submission_user_id`
- `comment_id`

## Safety Notes

- Always run `--delete-test-mode` before `--delete`.
- Live deletion cannot be undone through this script.
- `--delete` and `--delete-test-mode` are mutually exclusive.
- `--delete` requires `--confirm-delete`.

## Troubleshooting

- `Missing CANVAS_BASE_URL and/or CANVAS_API_TOKEN`: Ensure `.env` exists and includes both variables.
- `403` or permission errors: Confirm your Canvas token has access to the target course/assignment and delete permissions.
- `404` on delete: The comment may already be removed, or not accessible to your token scope.

## Project Files

- `canvas_comment_tool.py`: main CLI script.
- `requirements.txt`: Python dependencies.
- `.env.example`: environment variable template.
- `.gitignore`: ignored local/dev/generated files.
- `LICENSE`: MIT license text.

## License

MIT. See `LICENSE`.
