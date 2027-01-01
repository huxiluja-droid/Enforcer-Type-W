/* Our own small recorder (28 Dec 2026): starts a program and writes down, in order and with names, what it and all its children do.
   recorder OUT PROGRAM ARGS...            only writes down (trial run on a copy)
   recorder -w ALLOW ROOT OUT PROGRAM...   CONSTANT WATCH: every step must be in ALLOW (what the trial run did), else everything is stopped BEFORE the step happens. Also a wall: Landlock, writing only below ROOT, no TCP
    one line per action: pid TAB kind TAB detail TAB name TAB name2. The last line is END; without it something was missed.
   recorder -t ROOT OUT PROGRAM...         trial run on a real computer: writes down, wall on, and stopped before anything that reaches past ROOT (network, rights, other programs, whatever it cannot follow)
   recorder -f ROOT OUT PROGRAM...         LIGHT WATCH for a program that WillGate allowed: wall on, no list, but stopped before a serious step (see serious)
   recorder -o ROOT OUT PROGRAM...         only the wall, no watching (to test the wall alone)
   Only for the sealed Linux VM (x86-64). It does not stop anything. Programs with threads or shared memory are marked as lost: they could change a name while it is being checked. */
#define _GNU_SOURCE
#include <sched.h>
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/mount.h>
#include <sys/resource.h>
#include <dirent.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/prctl.h>
#include <sys/uio.h>
#include <sys/user.h>
#include <stddef.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
#define MAX 1024
static struct T { pid_t pid; int started, always; char kind[16], detail[32], a[PATH_MAX], b[PATH_MAX]; int wait, isopen, fresh, starts; } *t[MAX];
static FILE *out;
static int live, trial, follow, bad, launched; static char **ok; static int oks; static const char *root = "", *place = "";
static struct T *get(pid_t p, int make) {
  int f = -1;
  for (int i = 0; i < MAX; i++) { if (t[i] && t[i]->pid == p) return t[i]; if (!t[i] && f < 0) f = i; }
  if (!make || f < 0) return NULL;
  t[f] = calloc(1, sizeof(struct T)); t[f]->pid = p; return t[f];
}
static void drop(pid_t p) { for (int i = 0; i < MAX; i++) if (t[i] && t[i]->pid == p) { free(t[i]); t[i] = NULL; } }
static void put(const char *s) { for (; *s; s++) { unsigned char c = *s; if (c < 32 || c == 127 || c == '\\') fprintf(out, "\\x%02x", c); else fputc(c, out); } }
static void line(pid_t p, const char *k, const char *d, const char *a, const char *b) { if (!launched && (live || trial || follow) && strcmp(k, "run")) return; /* building the wall is no step of the program */ if (!strcmp(k, "lost")) bad = 1; fprintf(out, "%d\t%s\t%s\t", p, k, d); put(a); fputc('\t', out); put(b); fputc('\n', out); fflush(out); }
static int mem(pid_t p, unsigned long at, void *to, size_t n) { struct iovec l = {to, n}, r = {(void *)at, n}; return process_vm_readv(p, &l, 1, &r, 1, 0) == (ssize_t)n; }
static int text(pid_t p, unsigned long at, char *to) {
  for (int i = 0; i < PATH_MAX; i++) { if (!mem(p, at + i, to + i, 1)) { to[0] = 0; return 0; } if (!to[i]) return 1; }
  to[0] = 0; return 0;
}
/* Follows a name the way the kernel does it FOR THE WATCHED PROGRAM: /proc/self is that program, not this recorder. last: follow the last part too when it is a link.
   0 = a folder on the way is not there; then "to" is the name as far as known, tidied up */
static int real(pid_t p, const char *in, char *to, int last) {
  static char todo[PATH_MAX * 3], rest[PATH_MAX * 3]; char got[PATH_MAX * 2] = "", at[PATH_MAX * 2 + 300], l[PATH_MAX]; int hops = 0, lost = 0; struct stat st;
  if (strlen(in) >= sizeof todo) { strcpy(to, "?"); return 0; } strcpy(todo, in); char *c = todo;
  for (;;) {
    while (*c == '/') c++;
    if (!*c) break;
    char *e = c; while (*e && *e != '/') e++;
    size_t n = e - c; char *f = e; while (*f == '/') f++; int end = !*f;
    if (n > 255) { strcpy(to, "?"); return 0; }
    if (n == 1 && c[0] == '.') { c = e; continue; }
    if (n == 2 && c[0] == '.' && c[1] == '.' && !lost) { char *q = strrchr(got, '/'); if (q) *q = 0; c = e; continue; }
    if (strlen(got) + n + 32 >= PATH_MAX) { strcpy(to, "?"); return 0; }
    if (!strcmp(got, "/proc") && n == 4 && !strncmp(c, "self", 4)) { sprintf(got, "/proc/%d", p); c = e; continue; }
    if (!strcmp(got, "/proc") && n == 11 && !strncmp(c, "thread-self", 11)) { sprintf(got, "/proc/%d/task/%d", p, p); c = e; continue; }
    sprintf(at, "%s/%.*s", got, (int)n, c);
    if (lost || (end && !last)) { strcpy(got, at); c = e; continue; }
    if (lstat(at, &st)) { if (!end) lost = 1; strcpy(got, at); c = e; continue; }
    if (S_ISLNK(st.st_mode)) {
      ssize_t k = readlink(at, l, sizeof l - 1); if (k < 0 || ++hops > 40) { strcpy(to, "?"); return 0; } l[k] = 0;
      if (l[0] != '/' && !strncmp(at, "/proc/", 6) && strstr(l, ":[")) { strcpy(got, at); c = e; continue; }          /* a pipe or the like: no name */
      if (strlen(l) + strlen(e) + 2 >= sizeof rest) { strcpy(to, "?"); return 0; }
      sprintf(rest, "%s%s", l, e); strcpy(todo, rest); c = todo; if (l[0] == '/') got[0] = 0; continue;
    }
    strcpy(got, at); c = e;
  }
  if (strlen(got) >= PATH_MAX) { strcpy(to, "?"); return 0; }
  strcpy(to, got[0] ? got : "/"); return !lost;
}
/* the real place of a name: relative to the program's folder, links in the folders followed, the last part left as it is */
static void full(pid_t p, int dir, unsigned long at, char *to) {
  char s[PATH_MAX], w[64], base[PATH_MAX], j[PATH_MAX * 2 + 2]; ssize_t n;
  if (!text(p, at, s)) { strcpy(to, "?"); return; }
  if (s[0] == '/') strcpy(j, s);
  else {
    if (dir == AT_FDCWD) sprintf(w, "/proc/%d/cwd", p); else sprintf(w, "/proc/%d/fd/%d", p, dir);
    n = readlink(w, base, sizeof base - 1); if (n < 0) { strcpy(to, "?"); return; } base[n] = 0; if (!s[0]) { strcpy(to, base); return; } sprintf(j, "%s/%s", base, s);
  }
  real(p, j, to, 0);
}
/* its own /proc/NUMBER becomes /proc/self: that number is different in every run */
static void own(pid_t p, char *a) { char w[32], q[PATH_MAX]; size_t n = sprintf(w, "/proc/%d", p); if (!strncmp(a, w, n) && (!a[n] || a[n] == '/') && strlen(a) < PATH_MAX - 8) { strcpy(q, a + n); sprintf(a, "/proc/self%s", q); } }
static void set(struct T *x, const char *k, const char *d) { snprintf(x->kind, 16, "%s", k); snprintf(x->detail, 32, "%s", d); x->wait = 1; }
static void fdname(pid_t p, int fd, char *to) { char w[64]; sprintf(w, "/proc/%d/fd/%d", p, fd); ssize_t n = readlink(w, to, PATH_MAX - 1); if (n < 0) strcpy(to, "?"); else to[n] = 0; }
static const char *there(const char *p) { struct stat s; return lstat(p, &s) ? "new" : S_ISDIR(s.st_mode) ? "folder" : "had"; }
static void enter(struct T *x, struct __ptrace_syscall_info *i) {
  pid_t p = x->pid; unsigned long *a = (unsigned long *)i->entry.args; long nr = i->entry.nr; x->wait = x->always = x->isopen = x->fresh = x->starts = 0; x->a[0] = x->b[0] = 0;
  if (i->arch != AUDIT_ARCH_X86_64 || (nr & 0x40000000)) { line(p, "lost", "other-kind-of-call", "", ""); return; }
  int dir = AT_FDCWD, fl; unsigned long at;
  switch (nr) {
  case SYS_creat: dir = AT_FDCWD; at = a[0]; fl = O_WRONLY | O_CREAT | O_TRUNC; goto op;
  case SYS_open: at = a[0]; fl = a[1]; goto op;
  case SYS_openat: dir = a[0]; at = a[1]; fl = a[2]; goto op;
  case SYS_openat2: { unsigned long long f; dir = a[0]; at = a[1]; if (!mem(p, a[2], &f, 8)) { line(p, "lost", "openat2", "", ""); return; } fl = (int)f; }
  op: full(p, dir, at, x->a); { int w = (fl & O_ACCMODE) != O_RDONLY || (fl & (O_CREAT | O_TRUNC)); if ((fl & O_PATH) == O_PATH) return; char q[PATH_MAX]; const char *was = there(x->a); if (!(fl & O_NOFOLLOW) && real(p, x->a, q, 1)) strcpy(x->a, q); x->fresh = (fl & O_CREAT) && (fl & O_EXCL) && !strcmp(was, "new"); set(x, w ? "write" : (fl & O_DIRECTORY) ? "list" : "read", was); x->isopen = 1; } return;
  case SYS_execve: full(p, dir, a[0], x->a); x->starts = 1; return;          /* a start that is refused is written down in leave() */
  case SYS_execveat: full(p, a[0], a[1], x->a); x->starts = 1; return;
  case SYS_truncate: full(p, dir, a[0], x->a); set(x, "write", there(x->a)); return;
  case SYS_unlink: case SYS_rmdir: full(p, dir, a[0], x->a); set(x, "delete", there(x->a)); return;
  case SYS_unlinkat: full(p, a[0], a[1], x->a); set(x, "delete", there(x->a)); return;
  case SYS_rename: full(p, dir, a[0], x->a); full(p, dir, a[1], x->b); set(x, "move", there(x->b)); return;
  case SYS_renameat: case SYS_renameat2: full(p, a[0], a[1], x->a); full(p, a[2], a[3], x->b); set(x, "move", there(x->b)); return;
  case SYS_mkdir: full(p, dir, a[0], x->a); x->fresh = !strcmp(there(x->a), "new"); set(x, "write", "folder"); return;
  case SYS_mkdirat: full(p, a[0], a[1], x->a); x->fresh = !strcmp(there(x->a), "new"); set(x, "write", "folder"); return;
  case SYS_link: full(p, dir, a[0], x->a); full(p, dir, a[1], x->b); set(x, "link", "hard"); return;
  case SYS_linkat: full(p, a[0], a[1], x->a); full(p, a[2], a[3], x->b); set(x, "link", "hard"); return;
  case SYS_symlink: text(p, a[0], x->a); full(p, dir, a[1], x->b); set(x, "link", "soft"); return;
  case SYS_symlinkat: text(p, a[0], x->a); full(p, a[1], a[2], x->b); set(x, "link", "soft"); return;
  case SYS_mknod: full(p, dir, a[0], x->a); set(x, "settings", "device"); return;
  case SYS_mknodat: full(p, a[0], a[1], x->a); set(x, "settings", "device"); return;
  case SYS_chmod: case SYS_chown: case SYS_lchown: case SYS_setxattr: case SYS_lsetxattr: case SYS_removexattr: case SYS_lremovexattr: full(p, dir, a[0], x->a); set(x, "settings", "rights"); return;
  case SYS_fchmodat: case SYS_fchownat: case 452: full(p, a[0], a[1], x->a); set(x, "settings", "rights"); return;
  case SYS_fchmod: case SYS_fchown: case SYS_fsetxattr: case SYS_fremovexattr: fdname(p, a[0], x->a); set(x, "settings", "rights"); return;
  case SYS_sendmsg: case SYS_sendmmsg: { unsigned long to; unsigned int len; if (!mem(p, a[1], &to, 8) || !mem(p, a[1] + 8, &len, 4)) { line(p, "lost", "message", "", ""); return; } if (nr == SYS_sendmmsg && a[2] > 1) { line(p, "lost", "many-messages", "", ""); return; } if (!to || !len) return; at = to; fl = len; goto net; }
  /* memory that two of them share: one could change a file name while the other one is being checked, so nothing read from it is certain */
  case SYS_clone: case SYS_clone3: { unsigned long f = a[0]; if (nr == SYS_clone3 && !mem(p, a[0], &f, 8)) f = 0x00800000; if (f & 0x00800000) line(p, "lost", "hides-a-child", "", ""); else if ((f & 0x100) && !(f & 0x4000)) line(p, "lost", "threads", "", ""); return; }
  case SYS_mmap: if ((a[3] & 1) && ((a[3] & 0x20) || (a[2] & 2))) line(p, "lost", "shared-memory", "", ""); else if (a[3] & 1) { char q[PATH_MAX]; fdname(p, (int)a[4], q); if (strncmp(q, "/usr/", 5)) line(p, "lost", "shared-memory", "", ""); } return;
  case SYS_shmget: case SYS_shmat: line(p, "lost", "shared-memory", "", ""); return;
  case SYS_socket: if (a[0] == AF_UNIX || a[0] == AF_NETLINK) return; sprintf(x->a, "a network socket"); set(x, "net", "opens"); x->always = 1; return;
  case SYS_connect: at = a[1]; fl = a[2]; goto net;
  case SYS_bind: at = a[1]; fl = a[2]; goto net;
  case SYS_sendto: at = a[4]; fl = a[5]; if (!at) return; goto net;
  net: { union { struct sockaddr s; struct sockaddr_in i; struct sockaddr_in6 j; struct sockaddr_un u; char c[128]; } s; memset(&s, 0, sizeof s); if (fl > 127) fl = 127; if (fl < 2 || !mem(p, at, &s, fl)) { line(p, "lost", "address", "", ""); return; }
    char h[64] = "";
    if (s.s.sa_family == AF_INET) { inet_ntop(AF_INET, &s.i.sin_addr, h, 64); sprintf(x->a, "%s:%d", h, ntohs(s.i.sin_port)); } else if (s.s.sa_family == AF_INET6) { inet_ntop(AF_INET6, &s.j.sin6_addr, h, 64); sprintf(x->a, "%s:%d", h, ntohs(s.j.sin6_port)); }
    else if (s.s.sa_family == AF_UNIX) { sprintf(x->a, "unix:%.100s", s.u.sun_path); set(x, "net", "unix"); return; } else if (s.s.sa_family == AF_NETLINK || s.s.sa_family == AF_UNSPEC) return; else sprintf(x->a, "family %d", s.s.sa_family);
    set(x, "net", nr == SYS_bind ? "listens" : "connects"); x->always = 1; return; }
  case SYS_kill: { int k = (int)a[0]; if (!a[1]) return; if (k > 0 ? get(k, 0) != NULL : k == 0) return; sprintf(x->a, "%d", k); set(x, "settings", "stops-program"); x->always = 1; return; }
  case SYS_tkill: if (!get((int)a[0], 0)) { sprintf(x->a, "%d", (int)a[0]); set(x, "settings", "stops-program"); x->always = 1; } return;
  case SYS_tgkill: if (!get((int)a[1], 0)) { sprintf(x->a, "%d", (int)a[1]); set(x, "settings", "stops-program"); x->always = 1; } return;
  case SYS_io_uring_setup: case SYS_ptrace: case SYS_process_vm_writev: case SYS_mount: case SYS_umount2: case SYS_chroot: case SYS_pivot_root: case SYS_unshare: case SYS_setns: case SYS_bpf: case SYS_pidfd_send_signal: case SYS_open_by_handle_at: case SYS_pidfd_getfd: case SYS_userfaultfd: case SYS_perf_event_open: case SYS_init_module: case SYS_finit_module: case SYS_kexec_load: case SYS_keyctl: case SYS_add_key: case SYS_move_mount: case SYS_fsopen: case SYS_open_tree: case SYS_mount_setattr: case SYS_swapon: case SYS_reboot: case SYS_acct: case SYS_quotactl:
    sprintf(x->a, "call %ld", nr); set(x, "lost", "cannot-follow"); x->always = 1; return;
  default: if (nr > 448 && nr != 449 && nr != 451 && nr != 462) line(p, "lost", "new-kind-of-call", "", "");          /* newer than this recorder: never silent */
  }
}
/* ---- constant watch ---- */
static void esc(const char *s, char *to) { char *e = to; for (; *s; s++) { unsigned char c = *s; if (c < 32 || c == 127 || c == '\\') e += sprintf(e, "\\x%02x", c); else *e++ = c; } *e = 0; }
static int under(const char *a, const char *b) { size_t n = strlen(b); return !strncmp(a, b, n) && (!a[n] || a[n] == '/' || b[n - 1] == '/'); }
/* A temporary file gets another random name in every run (tmp + 8 or tmp. + 10 signs, as Python and mktemp make them). A NEW one, that cannot be anything of the user's, takes the place of one from the trial run: from then on it may do exactly what that one did */
static struct { char now[PATH_MAX], then[PATH_MAX]; } m[64]; static int ms;
static const char *asthen(const char *a, char *to) {
  int best = -1; for (int i = 0; i < ms; i++) if (under(a, m[i].now) && (best < 0 || strlen(m[i].now) > strlen(m[best].now))) best = i;
  if (best < 0 || strlen(m[best].then) + strlen(a) >= PATH_MAX) return a;
  sprintf(to, "%s%s", m[best].then, a + strlen(m[best].now)); return to;
}
static int listed(const char *k, const char *a, const char *b) {
  static char ta[PATH_MAX], tb[PATH_MAX]; if (strcmp(k, "run")) { a = asthen(a, ta); b = asthen(b, tb); }
  static char w[PATH_MAX * 9]; char *e = w + sprintf(w, "%s\t", k); esc(a, e); e += strlen(e); *e++ = '\t'; esc(b, e);
  for (int i = 0; i < oks; i++) if (!strcmp(ok[i], w)) return 1;
  return 0;
}
static int temporary(const char *n) {          /* how long the random part is, 0 = no such name */
  int k = 0; if (!strncmp(n, "sed", 3)) { for (n += 3; k < 6 && ((n[k] >= 'a' && n[k] <= 'z') || (n[k] >= 'A' && n[k] <= 'Z') || (n[k] >= '0' && n[k] <= '9')); k++) ; return k == 6 && !n[6] ? 9 : 0; }          /* sed -i */
  if (strncmp(n, "tmp", 3)) return 0; n += 3;
  if (*n == '.') { for (n++; k < 10 && ((n[k] >= 'a' && n[k] <= 'z') || (n[k] >= 'A' && n[k] <= 'Z') || (n[k] >= '0' && n[k] <= '9')); k++) ; return k == 10 ? 14 : 0; }
  for (; k < 8 && ((n[k] >= 'a' && n[k] <= 'z') || (n[k] >= '0' && n[k] <= '9') || n[k] == '_'); k++) ; return k == 8 ? 11 : 0;
}
static int another(struct T *x) {
  static char at[PATH_MAX]; const char *a = asthen(x->a, at), *n = strrchr(a, '/'); int k;
  if (!live || !x->fresh || strcmp(x->kind, "write") || !n || !under(x->a, root) || ms == 64 || !(k = temporary(n + 1)) || strchr(a, '\\')) return 0;
  size_t front = n + 1 - a;
  for (int i = 0; i < oks; i++) {
    char p[PATH_MAX]; size_t l = strlen(ok[i]); if (strncmp(ok[i], "write\t", 6) || l < 8 || l - 7 != strlen(a) || ok[i][l - 1] != '\t' || strchr(ok[i], '\\')) continue;
    memcpy(p, ok[i] + 6, l - 7); p[l - 7] = 0; struct stat s; int used = 0;
    if (strncmp(p, a, front) || strchr(p + front, '/') || temporary(p + front) != k || strcmp(p + front + k, n + 1 + k) || !lstat(p, &s)) continue;
    for (int j = 0; j < ms; j++) used |= !strcmp(m[j].then, p);
    if (used) continue;
    strcpy(m[ms].now, x->a); strcpy(m[ms++].then, p); return 1;
  }
  return 0;
}
static int calm(struct T *x) {          /* reading the system's own files, or a name that is not there */
  if (!strcmp(x->kind, "write") && !strcmp(x->detail, "folder") && !x->isopen && !x->fresh) return 1;          /* mkdir of a name that is already there: always refused by the system, nothing happens */
  if (!strcmp(x->kind, "net") && !strncmp(x->a, "unix:/var/run/nscd/", 19)) return 1;          /* the system's own book of user names */
  if (strcmp(x->kind, "read") && strcmp(x->kind, "list")) return !strcmp(x->kind, "write") && (!strcmp(x->a, "/dev/null") || !strcmp(x->a, "/dev/tty")) ? 1 : !strcmp(x->kind, "delete") && !strcmp(x->detail, "new");
  if (!strcmp(x->detail, "new")) return 1;
  const char *P[] = {"/usr/", "/lib/", "/lib64/", "/bin/", "/etc/ld.so.cache", "/etc/ld.so.preload", "/etc/locale.alias", "/etc/localtime", "/dev/null", "/dev/urandom", 0};
  for (int i = 0; P[i]; i++) if (under(x->a, P[i])) return 1;
  return 0;
}
static int far(struct T *x) {          /* trial run: does this step reach past the copy? Reading does not, the verdict looks at that afterwards */
  if (!strcmp(x->kind, "read") || !strcmp(x->kind, "list") || calm(x)) return 0;
  if (!strcmp(x->kind, "net") || !strcmp(x->kind, "lost") || !strcmp(x->kind, "settings")) return 1;
  return !under(x->a, root) && !(!strcmp(x->kind, "link") && !strcmp(x->detail, "soft")) || (x->b[0] && !under(x->b, root));
}
/* light watch: names this program made itself, so it may delete them again. Everything else in the folder is yours */
static char **born; static int borns, room;
static int isborn(const char *a) { for (int i = 0; i < borns; i++) if (!strcmp(born[i], a)) return 1; return 0; }
static void bear(const char *a) { if (isborn(a)) return; if (borns == room) { room = room ? room * 2 : 64; born = realloc(born, room * sizeof *born); if (!born) exit(2); } born[borns++] = strdup(a); }
static void unbear(const char *a) { for (int i = 0; i < borns; i++) if (!strcmp(born[i], a)) { free(born[i]); born[i--] = born[--borns]; } }
static void done(struct T *x) {          /* the step really happened */
  if (!strcmp(x->kind, "write") && (x->fresh || !strncmp(x->detail, "new", 3))) bear(x->a);
  else if (!strcmp(x->kind, "link")) bear(x->b);
  else if (!strcmp(x->kind, "delete")) unbear(x->a);
  else if (!strcmp(x->kind, "move")) {          /* a file of yours stays yours under its new name, also inside a folder that was moved */
    int mine = isborn(x->a) && (isborn(x->b) || !strncmp(x->detail, "new", 3));          /* put over a file of yours: the name stays yours */
    size_t n = strlen(x->a); unbear(x->a); unbear(x->b);
    for (int i = 0; i < borns; i++) if (!strncmp(born[i], x->a, n) && born[i][n] == '/') { char *q = malloc(strlen(x->b) + strlen(born[i]) - n + 1); if (!q) exit(2); sprintf(q, "%s%s", x->b, born[i] + n); free(born[i]); born[i] = q; }
    if (mine) bear(x->b);
  }
}
/* v0.5.1: rights and times belong to the file, not to the name: a link it made itself, or a second name, can stand for a file of yours */
static int itsown(const char *a) { char w[PATH_MAX]; struct stat s; return isborn(a) && realpath(a, w) && isborn(w) && !stat(w, &s) && (S_ISDIR(s.st_mode) || s.st_nlink == 1); }
static int serious(struct T *x) {
  if (calm(x)) return 0;
  if (!strcmp(x->kind, "net") || !strcmp(x->kind, "lost")) return 1;
  if (!strcmp(x->kind, "settings")) return !itsown(x->a);
  if (!strcmp(x->kind, "delete")) return !isborn(x->a);
  if (!strcmp(x->kind, "move")) return strncmp(x->detail, "new", 3) && !isborn(x->b) && !isborn(x->a) && strcmp(x->a, x->b);          /* one of your files over another. Its own new file over yours = writing to it (sed -i works like that); the old version is kept by enforce.py */
  if (!strcmp(x->kind, "read") || !strcmp(x->kind, "list")) {
    if (under(x->a, root) || strstr(x->a, "/.local/lib/python")) return 0;
    char w[PATH_MAX]; snprintf(w, sizeof w, "%s", place); char *c = strrchr(w, '/'); if (c) *c = 0; if (under(x->a, w)) return 0;          /* where the program itself is kept */
    const char *P[] = {"/home", "/root", "/mnt", "/media", "/srv", "/tmp", "/var/mail", "/var/spool", "/var/backups", "/run/user", "/etc/shadow", "/etc/gshadow", "/etc/sudoers", "/etc/sudoers.d", "/etc/ssh", 0};
    for (int i = 0; P[i]; i++) if (under(x->a, P[i])) return 1;
    if (!strncmp(x->a, "/proc/", 6) && x->a[6] >= '0' && x->a[6] <= '9') { char *s = strchr(x->a + 6, '/'); return s && (!strncmp(s, "/environ", 8) || !strncmp(s, "/mem", 4) || !strncmp(s, "/fd", 3)); }
  }
  return 0;          /* writing outside is refused by the wall */
}
/* bash x.sh, or ./x.sh with "#!" in it: the program is bash, but what really starts is a file of the folder. Read from /proc, so each word is exact */
static int starts(pid_t p, const char *exe, char *to) {
  static char w[65536], j[PATH_MAX * 2 + 2]; char base[PATH_MAX], q[64]; const char *n = strrchr(exe, '/'); struct stat s; to[0] = 0; n = n ? n + 1 : exe;
  const char *P[] = {"sh", "bash", "dash", "python", "perl", "ruby", "node", "php", "busybox", "env", 0}; int is = 0; for (int i = 0; P[i]; i++) is |= !strncmp(n, P[i], strlen(P[i])); if (!is) return 0;
  sprintf(q, "/proc/%d/cmdline", p); int fd = open(q, O_RDONLY | O_CLOEXEC); if (fd < 0) return 1; ssize_t k = read(fd, w, sizeof w - 1); close(fd); if (k <= 0) return 1; w[k] = 0;
  sprintf(q, "/proc/%d/cwd", p); ssize_t c = readlink(q, base, sizeof base - 1); if (c < 0) return 1; base[c] = 0;
  for (char *a = w + strlen(w) + 1; a < w + k; a += strlen(a) + 1) {
    if (a[0] == '-') { if (strlen(a) > 1 && a[1] != '-' && strpbrk(a, "ce")) return 0; continue; }          /* -c, -e: the code stands in the words themselves */
    if (strlen(a) >= PATH_MAX) return 1;
    if (a[0] == '/') strcpy(j, a); else sprintf(j, "%s/%s", base, a);
    return real(p, j, to, 1) && under(to, root) && !stat(to, &s) && S_ISREG(s.st_mode);
  }
  return 0;
}
static void stop(pid_t p, const char *k, const char *a, const char *b) {
  line(p, "STOPPED", k, a, b); ptrace(PTRACE_POKEUSER, p, offsetof(struct user, regs.orig_rax), -1L);
  for (int r = 0; r < 3; r++) for (int i = 0; i < MAX; i++) if (t[i]) kill(t[i]->pid, SIGKILL);
  fputs("END\n", out); fflush(out); while (waitpid(-1, NULL, __WALL) > 0 || errno == EINTR) ; exit(99);
}
/* ---- the wall (v0.5): four layers, all set by the program itself just before it starts, and none can be taken off again. If one cannot be made, nothing runs ---- */
static void nowall(const char *why) { fprintf(stderr, "no wall here: %s (%s)\n", why, strerror(errno)); _exit(126); }
static void tell(const char *f, const char *w) { int fd = open(f, O_WRONLY | O_CLOEXEC); if (fd < 0 || write(fd, w, strlen(w)) != (ssize_t)strlen(w)) nowall(f); close(fd); }
/* 1. a closed space: the whole disk read-only except the folder (so no rights, times or anything else outside it can change), no network, no shared memory with other programs */
static void space(void) {
  char w[64]; unsigned u = getuid(), g = getgid(); struct { unsigned long long set, clr, prop, ns; } ro = {1, 0, 0, 0}, rw = {0, 1, 0, 0};
  if (unshare(CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWNET | CLONE_NEWIPC)) nowall("closed space");
  tell("/proc/self/setgroups", "deny"); sprintf(w, "%u %u 1", u, u); tell("/proc/self/uid_map", w); sprintf(w, "%u %u 1", g, g); tell("/proc/self/gid_map", w);
  if (mount(NULL, "/", NULL, MS_REC | MS_SLAVE, NULL) || mount(root, root, NULL, MS_BIND | MS_REC, NULL)) nowall("folder");
  if (syscall(SYS_mount_setattr, AT_FDCWD, "/", 0x8000, &ro, sizeof ro)) nowall("read-only");
  if (syscall(SYS_mount_setattr, AT_FDCWD, root, 0, &rw, sizeof rw)) nowall("folder open");
  char at[PATH_MAX]; if (!getcwd(at, sizeof at) || chdir(at)) nowall("folder place");
}
/* 2. what it may read and write (Landlock) */
static unsigned long rights; static int rules;
static void may(const char *p, unsigned long can) {
  struct __attribute__((packed)) { unsigned long can; int fd; } one; struct stat st; int fd = open(p, O_PATH | O_CLOEXEC); if (fd < 0) return;
  if (!fstat(fd, &st) && !S_ISDIR(st.st_mode)) can &= 1 | 2 | 4 | 1 << 14 | 1 << 15;          /* a file has no "list" or "make" */
  one.can = can & rights; one.fd = fd; if (one.can && syscall(445, rules, 1, &one, 0)) nowall("rule"); close(fd);
}
static void unesc(const char *s, char *to) { for (; *s; s++) if (s[0] == '\\' && s[1] == 'x' && s[2] && s[3]) { unsigned k; sscanf(s + 2, "%2x", &k); *to++ = k; s += 3; } else *to++ = *s; *to = 0; }
static void lock(void) {
  struct { unsigned long fs, net, scoped; } r = {0, 0, 0}; const unsigned long LOOK = 4 | 8, RUN = 1;
  int v = syscall(444, NULL, 0, 1); if (v < 1) nowall("Landlock");
  r.fs = 0x1fff; if (v >= 2) r.fs |= 1 << 13; if (v >= 3) r.fs |= 1 << 14; if (v >= 4) r.net = 3; if (v >= 5) r.fs |= 1 << 15; if (v >= 6) r.scoped = 3;          /* start, write, read, list, make, delete, move, empty, orders to devices; TCP; nameless sockets and signals to programs outside */
  if (trial) r.fs &= ~LOOK;          /* the trial writes down what it reads and the verdict asks about it */
  rights = r.fs; rules = syscall(444, &r, v >= 6 ? 24 : v >= 4 ? 16 : 8, 0); if (rules < 0) nowall("Landlock rules");
  may(root, ~0UL); const char *D[] = {"/dev/null", "/dev/tty", 0}; for (int i = 0; D[i]; i++) may(D[i], 2 | 4 | 1 << 14 | 1 << 15);
  const char *P[] = {"/usr", "/lib", "/lib64", "/bin", "/sbin", 0}; for (int i = 0; P[i]; i++) may(P[i], LOOK | RUN);
  const char *R[] = {"/proc", "/dev/zero", "/dev/full", "/dev/random", "/dev/urandom", "/dev/fd", "/sys/devices/system/cpu", 0}; for (int i = 0; R[i]; i++) may(R[i], LOOK);
  char w[PATH_MAX]; DIR *d = opendir("/etc"); struct dirent *e;          /* the settings of the system, without the places of keys and passwords */
  while (d && (e = readdir(d))) { const char *n = e->d_name, *N[] = {".", "..", "ssh", "ssl", "shadow", "shadow-", "gshadow", "gshadow-", "sudoers", "sudoers.d", "security", "wireguard", "NetworkManager", "cups", "ppp", "openvpn", "krb5.keytab", 0}; int no = 0; for (int i = 0; N[i]; i++) no |= !strcmp(n, N[i]); if (!no) { snprintf(w, sizeof w, "/etc/%s", n); may(w, LOOK); } }
  if (d) closedir(d);
  may("/etc/ssl/certs", LOOK); may("/etc/ssl/openssl.cnf", LOOK);
  snprintf(w, sizeof w, "%s", place); char *c = strrchr(w, '/'); if (c && c != w) { *c = 0; d = opendir(w); while (d && (e = readdir(d))) if (!strncmp(e->d_name, "snippet.", 8)) { snprintf(c, sizeof w - (c - w), "/%s", e->d_name); may(w, 4 | RUN); } if (d) closedir(d); }          /* only the program itself, not what lies beside it */
  const char *h = getenv("HOME"); if (h && h[0] == '/') { snprintf(w, sizeof w, "%s/.local/lib", h); d = opendir(w); while (d && (e = readdir(d))) if (!strncmp(e->d_name, "python", 6)) { snprintf(w, sizeof w, "%s/.local/lib/%s", h, e->d_name); may(w, LOOK); } if (d) closedir(d); }
  for (int i = 0; i < oks; i++) if (!strcmp(ok[i], "only-the-folder\t\t")) return;          /* allowed by WillGate, no person said yes to reading elsewhere */
  for (int i = 0; i < oks; i++) {          /* constant watch: exactly what the trial read (a person said yes to it, or it was clean) */
    char k[PATH_MAX * 4 + 8]; int list = !strncmp(ok[i], "list\t", 5); if (!list && strncmp(ok[i], "read\t", 5) || strlen(ok[i]) >= sizeof k) continue;
    strcpy(k, ok[i] + 5); char *z = strchr(k, '\t'); if (z) *z = 0; if (strlen(k) >= sizeof w) continue; unesc(k, w); struct stat st; if (w[0] != '/' || under(w, root) || lstat(w, &st)) continue;
    may(w, S_ISDIR(st.st_mode) ? 8 : 4);
  }
}
/* 3. a filter on system calls. EACCES = refused, the program sees an ordinary error. clone3 cannot be looked into: "not there", and every program then uses clone */
static void filter(void) {
  static struct sock_filter f[400]; int n = 0;
#define S(c, k) f[n++] = (struct sock_filter)BPF_STMT(c, k)
#define J(c, k, a, b) f[n++] = (struct sock_filter)BPF_JUMP(c, k, a, b)
#define NO(e) S(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | (e))
#define ARG(i) S(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[i]))
#define NR S(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr))
  S(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)); J(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0); S(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS);
  NR; J(BPF_JMP | BPF_JGE | BPF_K, 0x40000000, 0, 1); S(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS);
  const int B[] = {SYS_socket, SYS_io_uring_setup, SYS_io_uring_enter, SYS_io_uring_register, SYS_ptrace, SYS_process_vm_readv, SYS_process_vm_writev, SYS_mount, SYS_umount2, SYS_chroot, SYS_pivot_root, SYS_unshare, SYS_setns, SYS_bpf, SYS_pidfd_getfd, SYS_pidfd_send_signal, SYS_open_by_handle_at, SYS_userfaultfd, SYS_perf_event_open, SYS_init_module, SYS_finit_module, SYS_delete_module, SYS_kexec_load, SYS_kexec_file_load, SYS_keyctl, SYS_add_key, SYS_request_key, SYS_move_mount, SYS_fsopen, SYS_fsconfig, SYS_fsmount, SYS_fspick, SYS_open_tree, SYS_mount_setattr, SYS_swapon, SYS_swapoff, SYS_reboot, SYS_acct, SYS_quotactl, SYS_syslog, SYS_settimeofday, SYS_clock_settime, SYS_adjtimex, SYS_sethostname, SYS_setdomainname, SYS_iopl, SYS_ioperm, SYS_personality};
  for (unsigned i = 0; i < sizeof B / sizeof *B; i++) { J(BPF_JMP | BPF_JEQ | BPF_K, B[i], 0, 1); NO(EACCES); }
  J(BPF_JMP | BPF_JEQ | BPF_K, SYS_clone3, 0, 1); NO(ENOSYS);
  J(BPF_JMP | BPF_JEQ | BPF_K, SYS_clone, 0, 4); ARG(0); J(BPF_JMP | BPF_JSET | BPF_K, 0x7E020000 | 0x00800000, 0, 1); NO(EACCES); NR;          /* no closed space of its own, no child that cannot be followed */
  J(BPF_JMP | BPF_JEQ | BPF_K, SYS_ioctl, 0, 5); ARG(1); J(BPF_JMP | BPF_JEQ | BPF_K, 0x5412, 1, 0); J(BPF_JMP | BPF_JEQ | BPF_K, 0x541C, 0, 1); NO(EACCES); NR;          /* typing into your terminal */
  S(BPF_RET | BPF_K, SECCOMP_RET_ALLOW);
  struct sock_fprog p = {n, f}; if (syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &p)) nowall("filter");
}
/* 4. limits, so that one program cannot take the whole computer */
static void limits4(void) {
  struct { int what; unsigned long most; } L[] = {{RLIMIT_CORE, 0}, {RLIMIT_FSIZE, 1UL << 30}, {RLIMIT_DATA, 4UL << 30}, {RLIMIT_NPROC, 256}};
  unsigned long half = (unsigned long)sysconf(_SC_PHYS_PAGES) * sysconf(_SC_PAGE_SIZE) / 2; if (half < L[2].most) L[2].most = half;
  for (int i = 0; i < 4; i++) { struct rlimit r; if (getrlimit(L[i].what, &r)) nowall("limit"); if (r.rlim_max == RLIM_INFINITY || r.rlim_max > L[i].most) r.rlim_max = L[i].most; if (r.rlim_cur == RLIM_INFINITY || r.rlim_cur > r.rlim_max) r.rlim_cur = r.rlim_max; if (setrlimit(L[i].what, &r)) nowall("limit"); }
}
static void wall(void) {
  space(); lock();
  for (int i = 0; i < 64; i++) prctl(PR_CAPBSET_DROP, i, 0, 0, 0);
  if (prctl(PR_SET_SECUREBITS, 0x2f, 0, 0, 0)) nowall("rights");          /* being "root" inside the closed space gives nothing back */
  if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || syscall(446, rules, 0)) nowall("Landlock on"); close(rules);
  struct { unsigned v; int pid; } h = {0x20080522, 0}; unsigned z[6] = {0}; if (syscall(SYS_capset, &h, z)) nowall("rights off");
  limits4(); filter();
}
static void leave(struct T *x, struct __ptrace_syscall_info *i) {
  if (x->starts) { x->starts = 0; if (i->exit.is_error && (i->exit.rval == -EACCES || i->exit.rval == -EPERM)) line(x->pid, "run", "program-refused", x->a, ""); return; }          /* it wanted to start this, and the wall or the rights said no */
  if (!x->wait) return;
  x->wait = 0; long r = i->exit.rval;
  if (i->exit.is_error && !x->always && (r == -ENOENT || r == -EEXIST || r == -ENOTDIR || r == -EISDIR || r == -ENOTEMPTY || r == -EINVAL || r == -ELOOP)) return;          /* nothing was there: nothing happened */
  if (x->isopen && !i->exit.is_error) { char q[PATH_MAX]; fdname(x->pid, r, q); if (q[0] == '/') strcpy(x->a, q); own(x->pid, x->a); }          /* the file that was really opened, links followed */
  if (follow && !i->exit.is_error) done(x);
  if (i->exit.is_error && !x->always) strncat(x->detail, "-refused", 31 - strlen(x->detail));
  line(x->pid, x->kind, x->detail, x->a, x->b);
}
int main(int n, char **v) {
  if (n < 3) return 2;
  if (!strcmp(v[1], "-o")) { if (n < 5) return 2; root = v[2]; place = v[3]; FILE *f = fopen(v[3], "we"); if (!f) return 2; fputs("END\n", f); fclose(f); wall(); execvp(v[4], v + 4); return 127; }
  if (!strcmp(v[1], "-t")) { if (n < 5) return 2; trial = 1; root = v[2]; v += 2; n -= 2; }
  if (!strcmp(v[1], "-f")) { if (n < 5) return 2; follow = 1; root = v[2]; v += 2; n -= 2; }
  if (!strcmp(v[1], "-w")) {
    if (n < 6) return 2;
    FILE *f = fopen(v[2], "re"); char *l = NULL; size_t z = 0; ssize_t k; if (!f) return 2;
    ok = calloc(100000, sizeof *ok); while (oks < 100000 && (k = getline(&l, &z, f)) > 0) { if (l[k - 1] == '\n') l[k - 1] = 0; ok[oks++] = strdup(l); }
    fclose(f); live = 1; root = v[3]; v += 3; n -= 3;
  }
  place = v[1]; int fd = open(v[1], O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600); if (fd < 0 || !(out = fdopen(fd, "w"))) return 2;
  cpu_set_t one; CPU_ZERO(&one); CPU_SET(sched_getcpu(), &one); sched_setaffinity(0, sizeof one, &one);          /* recorder and program take turns, so on one processor they wait far less for each other */
  pid_t c = fork(); if (!c) { ptrace(PTRACE_TRACEME, 0, 0, 0); raise(SIGSTOP); if (live || trial || follow) wall(); execvp(v[2], v + 2); _exit(127); }
  int s, code = 0; if (waitpid(c, &s, 0) != c || !WIFSTOPPED(s)) return 2;
  if (ptrace(PTRACE_SETOPTIONS, c, 0, PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK | PTRACE_O_TRACECLONE | PTRACE_O_TRACEEXEC | PTRACE_O_EXITKILL)) return 2;
  get(c, 1)->started = 1; ptrace(PTRACE_SYSCALL, c, 0, 0);
  for (;;) {
    pid_t p = waitpid(-1, &s, __WALL); if (p < 0) { if (errno == EINTR) continue; break; }
    if (WIFEXITED(s) || WIFSIGNALED(s)) { if (p == c) code = WIFEXITED(s) ? WEXITSTATUS(s) : 128 + WTERMSIG(s); drop(p); continue; }
    struct T *x = get(p, 1); int sig = WSTOPSIG(s), ev = s >> 16; if (!x) { line(p, "lost", "too-many", "", ""); kill(p, SIGKILL); continue; }
    if (sig == (SIGTRAP | 0x80)) {
      struct __ptrace_syscall_info i; memset(&i, 0, sizeof i); if (ptrace(PTRACE_GET_SYSCALL_INFO, p, sizeof i, &i) <= 0) line(p, "lost", "info", "", ""); else if (i.op == PTRACE_SYSCALL_INFO_ENTRY) { bad = 0; enter(x, &i); if (x->wait) { own(p, x->a); own(p, x->b); } if (live && launched && (bad || (x->wait && !calm(x) && !listed(x->kind, x->a, x->b) && !another(x)))) stop(p, bad ? "lost" : x->kind, x->a, x->b); if (follow && launched && (bad || (x->wait && serious(x)))) stop(p, bad ? "lost" : x->kind, x->a, x->b); if (trial && launched && (bad || (x->wait && far(x)))) stop(p, bad ? "lost" : x->kind, x->a, x->b); } else if (i.op == PTRACE_SYSCALL_INFO_EXIT) leave(x, &i);
      sig = 0;
    } else if (ev == PTRACE_EVENT_EXEC) {
      char w[64], e[PATH_MAX], a[2000]; sprintf(w, "/proc/%d/exe", p); ssize_t k = readlink(w, e, sizeof e - 1); e[k < 0 ? 0 : k] = 0; sprintf(w, "/proc/%d/cmdline", p); int f = open(w, O_RDONLY | O_CLOEXEC); k = f < 0 ? 0 : read(f, a, sizeof a - 1); if (f >= 0) close(f); if (k < 0) k = 0; a[k] = 0; for (int q = 0; q + 1 < k; q++) if (!a[q]) a[q] = '\n';
      x->wait = x->starts = 0; line(p, "run", "program", e, a); if (follow && launched && ((!under(e, "/usr/") && !under(e, "/bin/")) || starts(p, e, x->a))) stop(p, "run", x->a[0] ? x->a : e, ""); launched = 1; if (live && !listed("run", e, "")) stop(p, "run", e, a); sig = 0;
    } else if (ev) { unsigned long kid = 0; ptrace(PTRACE_GETEVENTMSG, p, 0, &kid); struct T *y = get(kid, 1); if (live && !y) stop(p, "lost", "too-many", ""); sig = 0; }
    else if (sig == SIGSTOP && !x->started) { x->started = 1; sig = 0; }
    ptrace(PTRACE_SYSCALL, p, 0, sig);
  }
  fputs("END\n", out); fclose(out); return code;
}
