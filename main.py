# high level input/output management

import argparse
from typing import Any

import pipeline

from dossier import Dossier


def render(dossier: Dossier) -> str:
    """Render a Dossier object as a human-readable string.

    Args:
        dossier: The Dossier object to render

    Returns:
        Formatted string representation of the dossier suitable for display
    """
    lines = [f"Dossier for @{dossier.artist.twitter_handle}", ""]

    accounts = dossier.artist.accounts
    lines.append(f"Accounts found: {len(accounts)}")
    for account in accounts:
        lines.append(f"  - {account.platform}: {account.profile_url}")
    lines.append(f"Images collected: {len(dossier.artist.images)}")
    lines.append("")

    grouped = dossier.by_category()
    if not grouped:
        lines.append("No findings yet -- analyzers are still mostly stubs.")
        return "\n".join(lines)

    for category, findings in grouped.items():
        lines.append(f"== {category.value} ==")
        for finding in findings:
            lines.append(f"  [{finding.confidence.value}] {finding.description}")
            for url in finding.source_urls:
                lines.append(f"      source: {url}")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    """Main entry point for the Satella application.

    Parses command line arguments, runs the analysis pipeline,
    and prints the results to stdout.
    """
    parser = argparse.ArgumentParser(
        description="Satella: assembles evidence for a human to judge whether "
        "an artist (by twitter handle) is tracing AI art. Satella does not decide."
    )
    parser.add_argument("handle", help="twitter handle, without the @")
    parser.add_argument("--gelbooru-tag", dest="gelbooru_tag", help="Gelbooru artist tag (may differ from Twitter handle)")
    parser.add_argument("--pixiv-id", dest="pixiv_id", help="Pixiv numeric user ID")
    parser.add_argument("--pixiv-username", dest="pixiv_username", help="Pixiv username/handle")
    parser.add_argument("--etsy-shop", dest="etsy_shop", help="Etsy shop name")
    args = parser.parse_args()

    dossier = pipeline.run(
        twitter_handle=args.handle,
        gelbooru_tag=args.gelbooru_tag,
        pixiv_id=args.pixiv_id,
        pixiv_username=args.pixiv_username,
        etsy_shop=args.etsy_shop,
    )
    print(render(dossier))


if __name__ == "__main__":
    main()


__all__ = ["render", "main"]
