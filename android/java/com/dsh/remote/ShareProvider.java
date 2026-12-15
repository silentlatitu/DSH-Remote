package com.dsh.remote;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;

import java.io.File;
import java.io.FileNotFoundException;

/** 把缓存目录里的文件安全地暴露给分享目标（只读）。 */
public class ShareProvider extends ContentProvider {
    public static final String AUTHORITY = "com.dsh.remote.share";

    private File dir() {
        File d = new File(getContext().getCacheDir(), "shared");
        if (!d.exists()) { d.mkdirs(); }
        return d;
    }

    private File fileOf(Uri uri) throws FileNotFoundException {
        String name = uri.getLastPathSegment();
        if (name == null || name.length() == 0 || name.contains("/") || name.contains("..")) {
            throw new FileNotFoundException("bad name");
        }
        File f = new File(dir(), name);
        if (!f.isFile()) { throw new FileNotFoundException(name); }
        return f;
    }

    @Override public boolean onCreate() { return true; }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        try {
            File f = fileOf(uri);
            if (projection == null) {
                projection = new String[] { MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.SIZE };
            }
            MatrixCursor c = new MatrixCursor(projection);
            Object[] row = new Object[projection.length];
            for (int i = 0; i < projection.length; i++) {
                String col = projection[i];
                if (MediaStore.MediaColumns.DISPLAY_NAME.equals(col)) { row[i] = f.getName(); }
                else if (MediaStore.MediaColumns.SIZE.equals(col)) { row[i] = f.length(); }
                else { row[i] = null; }
            }
            c.addRow(row);
            return c;
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    public String getType(Uri uri) {
        String name = uri == null ? "" : String.valueOf(uri.getLastPathSegment());
        int dot = name.lastIndexOf('.');
        String ext = dot >= 0 ? name.substring(dot + 1).toLowerCase() : "";
        String mime = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        return mime == null ? "application/octet-stream" : mime;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File f = fileOf(uri);
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Uri insert(Uri uri, ContentValues values) { return null; }

    @Override public int delete(Uri uri, String selection, String[] selectionArgs) { return 0; }

    @Override public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) { return 0; }
}
