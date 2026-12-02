# Shared by both nginx configs: how user-uploaded files are served.
# Uploads are untrusted input, so they are served as inert images only:
#  * GET/HEAD only, no directory listing, no dot-files;
#  * only .jpg/.jpeg/.png/.webp are answered, everything else is 404 (a renamed script or HTML is never served);
#  * nosniff + a CSP without scripts and with `sandbox`, so even a crafted file cannot run inside the shop's origin.
location ^~ /media/ {
    alias /data/media/;
    autoindex off;
    limit_except GET HEAD { deny all; }
    if ($uri ~ "/\.") { return 404; }
    if ($uri !~* "\.(jpe?g|png|webp)$") { return 404; }
    expires 7d;
    add_header Cache-Control "public";
    add_header X-Content-Type-Options "nosniff" always;
    add_header Content-Security-Policy "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox" always;
    access_log off;
}
