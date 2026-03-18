"""WordPress REST API client for fetching and updating posts with OCR content."""

import os
import re
import requests
from urllib.parse import urljoin


class WordPressClient:
    """Interact with WordPress REST API to read/write post content."""

    def __init__(self, site_url, username, app_password):
        self.site_url = site_url.rstrip("/")
        self.api_base = f"{self.site_url}/wp-json/wp/v2"
        self.auth = (username, app_password)
        self.session = requests.Session()
        self.session.auth = self.auth

    def _get(self, endpoint, params=None):
        url = f"{self.api_base}/{endpoint}"
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def _post(self, endpoint, json_data):
        url = f"{self.api_base}/{endpoint}"
        resp = self.session.post(url, json=json_data, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def get_category_id(self, slug):
        """Look up a category by slug and return its ID."""
        cats = self._get("categories", {"slug": slug})
        if cats:
            return cats[0]["id"]
        return None

    def get_posts(self, category_id=None, per_page=20, page=1, search=None):
        """Fetch posts, optionally filtered by category."""
        params = {"per_page": per_page, "page": page, "status": "any"}
        if category_id:
            params["categories"] = category_id
        if search:
            params["search"] = search
        return self._get("posts", params)

    def get_all_posts(self, category_id=None, search=None):
        """Fetch all posts matching the filter, handling pagination."""
        all_posts = []
        page = 1
        while True:
            posts = self.get_posts(
                category_id=category_id, per_page=100, page=page, search=search
            )
            if not posts:
                break
            all_posts.extend(posts)
            page += 1
        return all_posts

    def get_post(self, post_id):
        """Fetch a single post by ID."""
        return self._get(f"posts/{post_id}")

    def get_post_content(self, post_id):
        """Get the raw content of a post (what admins see in the editor)."""
        post = self.get_post(post_id)
        return {
            "id": post["id"],
            "title": post["title"]["rendered"],
            "content_raw": post["content"]["rendered"],
            "slug": post["slug"],
            "link": post["link"],
        }

    def update_post_content(self, post_id, new_content):
        """Update the content of a post."""
        return self._post(f"posts/{post_id}", {"content": new_content})

    def find_pdfs_in_post(self, post_content):
        """Extract PDF URLs from post HTML content."""
        pdf_pattern = r'href=["\']([^"\']+\.pdf)["\']'
        urls = re.findall(pdf_pattern, post_content, re.IGNORECASE)
        # Also check for embedded PDFs via iframe/object/embed
        embed_pattern = r'(?:src|data)=["\']([^"\']+\.pdf)["\']'
        urls.extend(re.findall(embed_pattern, post_content, re.IGNORECASE))
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for url in urls:
            if url not in seen:
                seen.add(url)
                unique.append(url)
        return unique

    def download_pdf(self, pdf_url, output_path):
        """Download a PDF file from the given URL."""
        if not pdf_url.startswith("http"):
            pdf_url = urljoin(self.site_url, pdf_url)
        resp = self.session.get(pdf_url, timeout=120, stream=True)
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return output_path

    def extract_text_blocks(self, html_content):
        """Extract visible text blocks from post HTML.

        Returns the raw HTML and a plain-text version for comparison.
        """
        # Simple HTML tag stripping for plain text extraction
        text = re.sub(r"<[^>]+>", "\n", html_content)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def get_media(self, media_id):
        """Fetch media item details."""
        return self._get(f"media/{media_id}")

    def search_media(self, search_term, mime_type="application/pdf"):
        """Search for media files by name."""
        params = {"search": search_term, "mime_type": mime_type, "per_page": 100}
        return self._get("media", params)
