import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;

/**
 * B15-04 emulation driver. It feeds raw HTTP requests (request line + headers + body, built by
 * ../poc.py) to the UNMODIFIED vendor handler loaded from wsmeasure.jar:
 *
 *   plugins.wsmeasure.user.httpRawEvent(ip, secure, version, key, head, contentType, query,
 *                                        cookieHeader, gzip, rawOut, bodyIn)
 *
 * i.e. the user-code method that HSYCO's RequestProcessor.httpRaw() dispatches to for
 * "POST /x/raw?upload" after the session-key check. The handler reads the POST body from
 * `bodyIn`, runs user.upload(".", body) and writes the HTTP response into `rawOut`, which is
 * captured here verbatim. The vendor jar itself is never patched; its classes are only loaded.
 *
 * usage: java -cp harness.jar:wsmeasure.jar UploadHarness wsmeasure.jar request1.http [request2.http ...]
 *        (must be started with the application directory as working directory)
 */
public class UploadHarness {
    public static void main(String[] args) throws Exception {
        File jar = new File(args[0]).getCanonicalFile();
        URLClassLoader cl = new URLClassLoader(new URL[] {jar.toURI().toURL()}, ClassLoader.getPlatformClassLoader());
        Class<?> user = Class.forName("plugins.wsmeasure.user", true, cl);
        System.out.println("[harness] vendor handler : " + user.getName().replace('.', '/') + ".class");
        System.out.println("[harness] loaded from    : " + user.getProtectionDomain().getCodeSource().getLocation().getPath());
        System.out.println("[harness] jar sha256     : " + sha256(jar));
        System.out.println("[harness] JVM " + System.getProperty("java.vm.name") + " " + System.getProperty("java.version")
                + ", os.arch=" + System.getProperty("os.arch") + ", user.dir=" + new File(".").getCanonicalPath());
        Method guv = user.getMethod("getUserVersion");
        String version = (String) guv.invoke(null);
        java.lang.reflect.Field checkpoint = user.getDeclaredField("CHECKPOINT");
        checkpoint.setAccessible(true);
        System.out.println("[harness] getUserVersion(): " + version + "  -> running CHECKPOINT = " + checkpoint.get(null));
        Class<?>[] sig = {String.class, boolean.class, String.class, String.class, boolean.class, String.class,
                String.class, String.class, String.class, BufferedOutputStream.class, BufferedInputStream.class};
        Method handler = user.getMethod("httpRawEvent", sig);
        System.out.println("[harness] handler        : " + handler);
        for (int i = 1; i < args.length; i++) {
            run(handler, new File(args[i]));
        }
        System.exit(0);
    }

    static void run(Method handler, File reqFile) throws Exception {
        byte[] req = Files.readAllBytes(reqFile.toPath());
        byte[] sep = "\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1);
        int at = -1;
        for (int i = 0; i + sep.length <= req.length; i++) {
            if (req[i] == '\r' && req[i + 1] == '\n' && req[i + 2] == '\r' && req[i + 3] == '\n') { at = i; break; }
        }
        String[] head = new String(req, 0, at, StandardCharsets.ISO_8859_1).split("\r\n");
        byte[] body = Arrays.copyOfRange(req, at + 4, req.length);
        String target = head[0].split(" ")[1];
        String query = target.substring(target.indexOf('?') + 1);
        String contentType = "", cookie = "";
        for (int j = 1; j < head.length; j++) {
            String[] kv = head[j].split(": ", 2);
            if (kv[0].equalsIgnoreCase("Content-Type")) contentType = kv[1];
            if (kv[0].equalsIgnoreCase("Cookie")) cookie = kv[1];
        }
        System.out.println();
        System.out.println("[harness] >>> " + head[0] + "   (request " + req.length + " bytes, body " + body.length + " bytes)");
        ByteArrayOutputStream resp = new ByteArrayOutputStream();
        try {
            handler.invoke(null, "192.168.1.50", false, "HTTP/1.1", "key=<session>", false, contentType, query, cookie, null,
                    new BufferedOutputStream(resp, 8192), new BufferedInputStream(new ByteArrayInputStream(body), 8192));
        } catch (InvocationTargetException e) {
            System.out.println("[harness] handler threw: " + e.getCause());
            e.getCause().printStackTrace(System.out);
        }
        System.out.println("[harness] <<< vendor response (" + resp.size() + " bytes):");
        for (String line : new String(resp.toByteArray(), StandardCharsets.ISO_8859_1).split("\r\n")) {
            System.out.println("[harness]     | " + line);
        }
    }

    static String sha256(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (java.io.InputStream in = Files.newInputStream(f.toPath())) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }
}
