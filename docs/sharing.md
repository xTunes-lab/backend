# Importing from another xTunes library

Set `XTUNES_SHARE_ORIGINS` on the receiving backend to a comma-separated list of trusted library origins you have permission to access, such as `https://music.example,https://archive.example:8443`. Restart the backend after changing its environment. By default the list is empty and remote imports return HTTP 403. Local ZIP import remains available.

Choose Share on a song and paste its link into the receiving library's upload page. The receiving server must be able to reach the source at the address in the link. Links use the source server's current song ID and grant no additional access. Keep the source backend behind appropriate access controls. The allowlist only controls outbound imports.

The importer accepts links of the form `https://music.example/download_music_bundle_by_id?id=1`, rejects redirects and limits bundles to 110 MiB.
