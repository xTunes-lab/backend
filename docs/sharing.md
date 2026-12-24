# Importing from another xTunes library

No server configuration is required. Paste an xTunes link from a library you have permission to use. The source must resolve to a public address. For private networks, use local ZIP import.

Choose Share on a song and paste its link into the receiving library's upload page. The receiving server must be able to reach the source at the address in the link. Links use the source server's current song ID and grant no additional access. Keep the source backend behind appropriate access controls.

The importer accepts links of the form `https://music.example/download_music_bundle_by_id?id=1`, rejects redirects and limits bundles to 110 MiB.
