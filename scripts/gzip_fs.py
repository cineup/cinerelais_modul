# PlatformIO pre-script: build the LittleFS image from a gzipped copy of data/.
#
# Text files (html/css/js/svg) are stored as <name>.gz only; the firmware serves
# them with "Content-Encoding: gzip" (index.html: 174 KB -> ~35 KB). data/ itself
# stays uncompressed and editable. Output: .pio/build/<env>/data_gz/
Import("env")

import gzip
import os
import shutil

GZIP_EXT = (".html", ".css", ".js", ".svg")

src_dir = env.subst("$PROJECT_DATA_DIR")
dst_dir = os.path.join(env.subst("$BUILD_DIR"), "data_gz")

if os.path.isdir(src_dir):
    shutil.rmtree(dst_dir, ignore_errors=True)
    for root, _dirs, files in os.walk(src_dir):
        out_dir = os.path.join(dst_dir, os.path.relpath(root, src_dir))
        os.makedirs(out_dir, exist_ok=True)
        for name in files:
            src = os.path.join(root, name)
            if name.lower().endswith(GZIP_EXT):
                with open(src, "rb") as f_in:
                    data = f_in.read()
                # mtime=0 -> identical input gives an identical file (stable ETag)
                with gzip.GzipFile(os.path.join(out_dir, name + ".gz"), "wb",
                                   compresslevel=9, mtime=0) as f_out:
                    f_out.write(data)
            else:
                shutil.copy2(src, os.path.join(out_dir, name))
    env.Replace(PROJECT_DATA_DIR=dst_dir)
    print("gzip_fs: LittleFS image built from %s" % dst_dir)
