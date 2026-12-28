// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;
import java.io.File;
import java.io.FileNotFoundException;

public final class CameraProvider extends ContentProvider {
    @Override public boolean onCreate() { return true; }

    private File resolve(Uri uri) throws java.io.IOException {
        File base = getContext().getCacheDir().getCanonicalFile();
        String path = uri.getPath() == null ? "" : uri.getPath().replaceFirst("^/+", "");
        File file = new File(base, path).getCanonicalFile();
        if (!file.getPath().startsWith(base.getPath() + File.separator) && !file.equals(base)) {
            throw new FileNotFoundException("Path outside provider root");
        }
        return file;
    }

    static int modeToMode(String mode) {
        if ("r".equals(mode)) return ParcelFileDescriptor.MODE_READ_ONLY;
        if ("w".equals(mode) || "wt".equals(mode)) return ParcelFileDescriptor.MODE_WRITE_ONLY | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE;
        if ("wa".equals(mode)) return ParcelFileDescriptor.MODE_WRITE_ONLY | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_APPEND;
        if ("rw".equals(mode)) return ParcelFileDescriptor.MODE_READ_WRITE | ParcelFileDescriptor.MODE_CREATE;
        if ("rwt".equals(mode)) return ParcelFileDescriptor.MODE_READ_WRITE | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE;
        throw new IllegalArgumentException("Invalid mode: " + mode);
    }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        try {
            return ParcelFileDescriptor.open(resolve(uri), modeToMode(mode));
        } catch (java.io.IOException e) {
            throw new FileNotFoundException(e.getMessage());
        }
    }

    @Override public String getType(Uri uri) {
        String name = uri.getLastPathSegment();
        String ext = MimeTypeMap.getFileExtensionFromUrl(name == null ? "" : name);
        return MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        try {
            File file = resolve(uri);
            if (projection == null) projection = new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
            MatrixCursor cursor = new MatrixCursor(projection, 1);
            Object[] row = new Object[projection.length];
            for (int i = 0; i < projection.length; i++) {
                if (OpenableColumns.DISPLAY_NAME.equals(projection[i])) row[i] = file.getName();
                if (OpenableColumns.SIZE.equals(projection[i])) row[i] = file.length();
            }
            cursor.addRow(row);
            return cursor;
        } catch (Exception e) { return null; }
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String selection, String[] args) {
        try { return resolve(uri).delete() ? 1 : 0; } catch (Exception e) { return 0; }
    }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { return 0; }
}
