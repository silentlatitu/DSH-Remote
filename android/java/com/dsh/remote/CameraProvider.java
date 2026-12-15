package com.dsh.remote;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;

/** 只服务一个临时拍照文件，给系统相机 App 写图用（避免 file:// 在 Android 7+ 被拒）。 */
public class CameraProvider extends ContentProvider {
    public static final String AUTHORITY = "com.dsh.remote.camera";
    public static final String FILE_NAME = "capture.jpg";

    public static File captureFile(android.content.Context ctx) {
        File dir = new File(ctx.getCacheDir(), "camera");
        if (!dir.exists()) { dir.mkdirs(); }
        return new File(dir, FILE_NAME);
    }

    public static Uri captureUri() {
        return Uri.parse("content://" + AUTHORITY + "/" + FILE_NAME);
    }

    @Override public boolean onCreate() { return true; }

    @Override public String getType(Uri uri) { return "image/jpeg"; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File f = captureFile(getContext());
        try {
            if (!f.getParentFile().exists()) { f.getParentFile().mkdirs(); }
            if (!f.exists()) { f.createNewFile(); }
        } catch (IOException e) { }
        int flags;
        if ("w".equals(mode) || "wt".equals(mode)) {
            flags = ParcelFileDescriptor.MODE_WRITE_ONLY | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE;
        } else if ("wa".equals(mode)) {
            flags = ParcelFileDescriptor.MODE_WRITE_ONLY | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_APPEND;
        } else if ("rw".equals(mode)) {
            flags = ParcelFileDescriptor.MODE_READ_WRITE | ParcelFileDescriptor.MODE_CREATE;
        } else {
            flags = ParcelFileDescriptor.MODE_READ_ONLY;
        }
        return ParcelFileDescriptor.open(f, flags);
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
                                  String[] selectionArgs, String sortOrder) {
        File f = captureFile(getContext());
        String[] cols = projection != null ? projection
                : new String[]{ OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        MatrixCursor c = new MatrixCursor(cols, 1);
        Object[] row = new Object[cols.length];
        for (int i = 0; i < cols.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(cols[i])) { row[i] = FILE_NAME; }
            else if (OpenableColumns.SIZE.equals(cols[i])) { row[i] = f.exists() ? f.length() : 0L; }
        }
        c.addRow(row);
        return c;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { return null; }

    @Override public int delete(Uri uri, String selection, String[] selectionArgs) { return 0; }

    @Override public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) { return 0; }
}
