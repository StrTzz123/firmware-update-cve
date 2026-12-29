/* xh.c - static x86-64 multi-call helper for the B10-20 (NETGEAR RAX120) bubblewrap jail.
 *
 * Build: gcc -static -O1 -o xh xh.c
 *
 * Inside the jail this one binary is bind-mounted over the vendor /bin/busybox, /sbin/mtd and
 * /usr/sbin/part_dev, so every program the firmware's net-cgi spawns through system()/popen()
 * ("cp /sbin/reboot /tmp/", "part_dev language", "/sbin/mtd write <file> /dev/mtd/0",
 * "/sbin/reboot") ends up here, dispatched on basename(argv[0]).  It also contains a fake
 * `datalib` (the vendor config daemon, UDP 127.0.0.1:2313) so that net-cgi sees a configured
 * router.  Nothing is written to flash and nothing is rebooted: the calls are only logged to
 * /opt/out and a copy of the data that would have been flashed is kept.
 *
 * Wire protocol of libconfig.so (config_get at 0x1444 -> 0xf78), recovered by disassembly:
 *   request  datagram = [op][name...]      op 2 = get, op 1 = set "name=value"
 *   reply    datagram = value string as-is (buf[recv_len] = 0, buffer returned to the caller)
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#define OUTDIR "/opt/out"
#define MAXKV 512
static FILE *xl;
static char *kn[MAXKV], *kv[MAXKV];
static int nkv;

static void xlog(const char *fmt, ...)
{
	va_list ap;
	if (!xl)
		xl = fopen(OUTDIR "/xh_exec.log", "a");
	if (!xl)
		return;
	fprintf(xl, "xh: ");
	va_start(ap, fmt);
	vfprintf(xl, fmt, ap);
	va_end(ap);
	fputc('\n', xl);
	fflush(xl);
}

static const char *base(const char *p)
{
	const char *s = strrchr(p, '/');
	return s ? s + 1 : p;
}

static int copy_file(const char *src, const char *dst)
{
	char buf[65536];
	int in = open(src, O_RDONLY), n, total = 0;
	if (in < 0)
		return -1;
	int out = open(dst, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (out < 0) {
		close(in);
		return -1;
	}
	while ((n = read(in, buf, sizeof(buf))) > 0) {
		if (write(out, buf, n) != n)
			break;
		total += n;
	}
	close(in);
	close(out);
	return total;
}

static int do_mtd(int argc, char **argv)
{
	int i;
	const char *img = NULL;
	xlog("applet mtd: argv:");
	for (i = 0; i < argc; i++)
		xlog("applet mtd:   argv[%d] = %s", i, argv[i]);
	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "write") || !strncmp(argv[i], "/dev/", 5) || argv[i][0] == '-')
			continue;
		img = argv[i];
	}
	if (!img) {
		xlog("applet mtd: no image argument - nothing to do");
		return 0;
	}
	if (copy_file(img, OUTDIR "/mtd0.written.bin") < 0) {
		xlog("applet mtd: copy of %s failed: %s", img, strerror(errno));
		return 1;
	}
	xlog("applet mtd: mtd write %s /dev/mtd/0 -> data would now be erased/written to /dev/mtd/0 (SIMULATED; copy kept as out/mtd0.written.bin)", img);
	return 0;
}

static int do_reboot(void)
{
	xlog("applet reboot: /sbin/reboot invoked by the firmware - reboot NOT executed");
	return 0;
}

static int do_part_dev(int argc, char **argv)
{
	const char *n = argc > 1 ? argv[1] : "";
	if (!strcmp(n, "language"))
		puts("/dev/mtd12");
	else if (!strcmp(n, "pot"))
		puts("/dev/mtd13");
	else if (!strcmp(n, "firmware") || !strcmp(n, "firmware2"))
		puts("/dev/mtd14");
	return 0;
}

static int do_cp(int argc, char **argv)
{
	char dst[512];
	struct stat st;
	if (argc < 3)
		return 1;
	snprintf(dst, sizeof(dst), "%s", argv[argc - 1]);
	if (!stat(dst, &st) && S_ISDIR(st.st_mode))
		snprintf(dst, sizeof(dst), "%s/%s", argv[argc - 1], base(argv[argc - 2]));
	copy_file(argv[argc - 2], dst);
	return 0;
}

/* ---- fake datalib ---------------------------------------------------------------------------- */
static const char *kv_get(const char *n)
{
	int i;
	for (i = 0; i < nkv; i++)
		if (!strcmp(kn[i], n))
			return kv[i];
	return "";
}

static void kv_set(const char *n, const char *v)
{
	int i;
	for (i = 0; i < nkv; i++)
		if (!strcmp(kn[i], n)) {
			kv[i] = strdup(v);
			return;
		}
	if (nkv < MAXKV) {
		kn[nkv] = strdup(n);
		kv[nkv] = strdup(v);
		nkv++;
	}
}

static void kv_load(const char *path)
{
	FILE *f = fopen(path, "r");
	char line[1024], *eq;
	if (!f)
		return;
	while (fgets(line, sizeof(line), f)) {
		if (line[0] == '#')
			continue;
		eq = strchr(line, '=');
		if (!eq)
			continue;
		*eq = 0;
		while (line[0] && (line[strlen(line) - 1] == ' ' || line[strlen(line) - 1] == '\t'))
			line[strlen(line) - 1] = 0;
		if (eq > line && eq[-1] && strlen(line) > 0) {
			char *v = eq + 1 + (eq[1] == '"' ? 1 : 0), *e;
			for (e = v + strlen(v); e > v && (e[-1] == '\n' || e[-1] == '\r' || e[-1] == ' ' || e[-1] == '"' || e[-1] == '\t'); e--)
				e[-1] = 0;
			kv_set(line, v);
		}
	}
	fclose(f);
}

static int do_datalib(const char *conffile)
{
	struct sockaddr_in a, peer;
	socklen_t pl;
	char buf[65536];
	int s = socket(AF_INET, SOCK_DGRAM, 0);
	int rdypipe[2];
	if (pipe(rdypipe) != 0)
		return 1;
	if (fork() > 0) {		/* parent: wait until the child is bound, then exit */
		char c;
		close(rdypipe[1]);
		read(rdypipe[0], &c, 1);
		return 0;
	}
	close(rdypipe[0]);
	signal(SIGCHLD, SIG_IGN);
	memset(&a, 0, sizeof(a));
	a.sin_family = AF_INET;
	a.sin_port = htons(2313);
	a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	if (bind(s, (struct sockaddr *)&a, sizeof(a)) != 0) {
		xlog("fake datalib: bind 127.0.0.1:2313 failed: %s", strerror(errno));
		return 1;
	}
	kv_load(conffile);
	xlog("fake datalib: listening on 127.0.0.1:2313, %d entries preloaded from %s", nkv, conffile);
	write(rdypipe[1], "1", 1);
	close(rdypipe[1]);
	for (;;) {
		ssize_t n = recvfrom(s, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&peer, &pl);
		int op;
		char *name, *eq;
		const char *v;
		if (n <= 0)
			continue;
		buf[n] = 0;
		op = buf[0];
		name = buf + 1;
		if (op == 2) {
			v = kv_get(name);
			xlog("fake datalib: GET  '%s' -> '%s'", name, v);
			sendto(s, v, strlen(v), 0, (struct sockaddr *)&peer, sizeof(peer));
		} else if (op == 1 && (eq = strchr(name, '=')) != NULL) {
			*eq = 0;
			kv_set(name, eq + 1);
			xlog("fake datalib: SET  '%s' = '%s'", name, eq + 1);
			sendto(s, "OK", 2, 0, (struct sockaddr *)&peer, sizeof(peer));
		} else {
			xlog("fake datalib: op %d '%s' (not supported, empty reply)", op, name);
			sendto(s, "", 0, 0, (struct sockaddr *)&peer, sizeof(peer));
		}
	}
}

/* ---- minimal "sh -c" -------------------------------------------------------------------------- */
static int run_list(char *s);

static int run_simple(char *cmd)
{
	char *tok[64], *file[3] = { NULL, NULL, NULL };
	int append[3] = { 0, 0, 0 }, nt = 0, i, fd, st = 0, rc;
	char *w, *sv, path[512];
	pid_t p;
	for (w = strtok_r(cmd, " \t", &sv); w && nt < 60; w = strtok_r(NULL, " \t", &sv)) {
		if (nt > 0 && !strcmp(w, ">")) {
			if ((w = strtok_r(NULL, " \t", &sv)))
				file[1] = w;
			continue;
		}
		if (nt > 0 && !strcmp(w, ">>")) {
			if ((w = strtok_r(NULL, " \t", &sv)))
				file[1] = w, append[1] = 1;
			continue;
		}
		if (nt > 0 && !strcmp(w, "<")) {
			if ((w = strtok_r(NULL, " \t", &sv)))
				file[0] = w;
			continue;
		}
		if (nt > 0 && !strcmp(w, "2>")) {
			if ((w = strtok_r(NULL, " \t", &sv)))
				file[2] = w;
			continue;
		}
		if (nt > 0 && !strcmp(w, "2>>")) {
			if ((w = strtok_r(NULL, " \t", &sv)))
				file[2] = w, append[2] = 1;
			continue;
		}
		if (w[0] == '\'' || w[0] == '"') {	/* strip quotes */
			size_t l = strlen(w);
			if (l > 1 && w[l - 1] == w[0])
				w[l - 1] = 0, w++;
		}
		tok[nt++] = w;
	}
	if (!nt)
		return 0;
	tok[nt] = NULL;
	p = fork();
	if (p == 0) {
		if (file[0] && (fd = open(file[0], O_RDONLY)) >= 0)
			dup2(fd, 0);
		if (file[1] && (fd = open(file[1], O_WRONLY | O_CREAT | (append[1] ? O_APPEND : O_TRUNC), 0644)) >= 0)
			dup2(fd, 1);
		if (file[2] && (fd = open(file[2], O_WRONLY | O_CREAT | (append[2] ? O_APPEND : O_TRUNC), 0644)) >= 0)
			dup2(fd, 2);
		if (!strcmp(tok[0], "echo")) {
			for (i = 1; i < nt; i++)
				printf("%s%s", i > 1 ? " " : "", tok[i]);
			printf("\n");
			_exit(0);
		}
		if (!strcmp(tok[0], "[") || !strcmp(tok[0], "test")) {
			struct stat sb;
			int neg = 0, r = 0;
			for (i = 1; i < nt && strcmp(tok[i], "]"); i++) {
				if (!strcmp(tok[i], "!"))
					neg = !neg;
				else if (!strcmp(tok[i], "-f") && i + 1 < nt)
					r = access(tok[++i], F_OK) == 0;
			}
			_exit(neg ? !r : r);
		}
		if (tok[0][0] == '/') {
			execv(tok[0], tok);
		} else {
			char *pathenv = strdup(getenv("PATH") ? getenv("PATH") : "/bin:/sbin:/usr/sbin"), *ps, *d;
			for (d = strtok_r(pathenv, ":", &ps); d; d = strtok_r(NULL, ":", &ps)) {
				snprintf(path, sizeof(path), "%s/%s", d, tok[0]);
				if (access(path, X_OK) == 0)
					execv(path, tok);
			}
		}
		xlog("command not available in jail: %s", tok[0]);
		_exit(127);
	}
	waitpid(p, &st, 0);
	rc = WIFEXITED(st) ? WEXITSTATUS(st) : 128;
	xlog("sh: \"%s\" finished with exit status %d", tok[0], rc);
	return rc;
}

/* simple commands joined with ';' or "&&" */
static int run_list(char *s)
{
	char *t, *op = NULL;
	int inq = 0, is_and = 0, rc;
	for (t = s; *t; t++) {
		if (*t == '\'' || *t == '"')
			inq = !inq;
		else if (!inq && *t == ';') {
			op = t;
			break;
		} else if (!inq && *t == '&' && t[1] == '&') {
			op = t;
			is_and = 1;
			break;
		}
	}
	if (!op)
		return run_simple(s);
	*op = 0;
	rc = run_list(s);
	if (is_and && rc != 0)
		return rc;
	return run_list(op + (is_and ? 2 : 1));
}

static int do_sh(int argc, char **argv)
{
	char *cmd;
	if (argc < 3 || strcmp(argv[1], "-c"))
		return 127;
	cmd = strdup(argv[2]);
	xlog("sh -c \"%s\"", cmd);
	return run_list(cmd);
}

int main(int argc, char **argv)
{
	const char *a = base(argv[0]);
	if (!strcmp(a, "sh"))
		return do_sh(argc, argv);
	if (!strcmp(a, "mtd"))
		return do_mtd(argc, argv);
	if (!strcmp(a, "reboot"))
		return do_reboot();
	if (!strcmp(a, "part_dev"))
		return do_part_dev(argc, argv);
	if (!strcmp(a, "cp"))
		return do_cp(argc, argv);
	if (!strcmp(a, "datalib"))
		return do_datalib(argc > 1 ? argv[1] : OUTDIR "/datalib.conf");
	if (!strcmp(a, "id")) {
		printf("uid=%u gid=%u\n", (unsigned)getuid(), (unsigned)getgid());
		return 0;
	}
	if (!strcmp(a, "sleep"))
		return argc > 1 ? (sleep(atoi(argv[1])), 0) : 0;
	xlog("applet '%s' not provided in jail (exit 127)", a);
	return 127;
}
