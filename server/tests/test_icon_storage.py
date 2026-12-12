"""The icon volume follows database commits, including a session closed without commit."""

import asyncio
import hashlib

from services.icon_storage import icon_directory
from services.post_visuals import create_icon, delete_icon

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle r="3"/></svg>'


def test_icon_file_follows_transaction(api):
    async def exercise():
        async with api.sessions() as db:
            discarded = await create_icon(db, "discarded", SVG)
            path = icon_directory() / discarded.storage_key
            assert path.is_file()
            await db.rollback()
            assert not path.exists()

            icon = await create_icon(db, "active", SVG)
            path = icon_directory() / icon.storage_key
            ident = icon.id
            await db.commit()
            assert hashlib.sha256(path.read_bytes()).hexdigest() == icon.sha256
            await delete_icon(db, ident)
            assert path.exists()
            await db.rollback()
            assert path.exists()
            await delete_icon(db, ident)
            await db.commit()
            assert not path.exists()

            abandoned = await create_icon(db, "abandoned", SVG)
            path = icon_directory() / abandoned.storage_key
        assert not path.exists()

    asyncio.run(exercise())


def test_icon_contents_are_verified_before_serving_and_selection(api):
    response = api.post("/api/icons", headers=api.admin_headers, data={"name": "Tree"},
                        files={"file": ("tree.svg", SVG, "image/svg+xml")})
    assert response.status_code == 201
    path, = icon_directory().glob("*.svg")
    path.write_bytes(b"changed")
    for _ in range(2):
        assert api.get(response.json()["url"], headers=api.admin_headers).status_code == 404
        assert api.put("/api/posts/1", headers=api.admin_headers,
                       json={"thumbnail_source": "icon:1"}).status_code == 422
        path.unlink(missing_ok=True)
