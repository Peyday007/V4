import ctypes as C, os, errno, sys
lib=C.CDLL("libseccomp.so.2",use_errno=True)
lib.seccomp_init.argtypes=[C.c_uint32]
lib.seccomp_init.restype=C.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p]
lib.seccomp_syscall_resolve_name.restype=C.c_int
lib.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint]
lib.seccomp_rule_add.restype=C.c_int
lib.seccomp_load.argtypes=[C.c_void_p]
lib.seccomp_load.restype=C.c_int
ctx=lib.seccomp_init(0x7fff0000)
assert ctx
for name in (b"socket",b"connect",b"accept",b"accept4",b"bind",b"listen",b"sendto",b"sendmsg",b"sendmmsg",b"recvfrom",b"recvmsg",b"recvmmsg"):
    nr=lib.seccomp_syscall_resolve_name(name)
    assert nr>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,nr,0)==0,name
assert lib.seccomp_load(ctx)==0
os.execvp(sys.argv[1],sys.argv[1:])
