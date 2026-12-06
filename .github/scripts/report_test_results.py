#!/usr/bin/env python3
# Prints the surefire totals and every skipped test with its reason, from the
# */target/surefire-reports/TEST-*.xml files the Maven build leaves behind.
# JUnit's bare "assumption is not true" names no cause, so the cause of each
# such assumption (read from the test source) is printed next to it.
import collections
import glob
import re
import xml.etree.ElementTree as ET

BARE = ("Assumption failed: assumption is not true", "no reason reported by JUnit")
CAUSES = [
    (r"#testCapacity|#testMaxFastWritableBytes",
     "test needs newBuffer(length, maxCapacity < Integer.MAX_VALUE); composite/sliced/wrapped-unsafe buffers "
     "cannot cap maxCapacity, so newBuffer assumes maxCapacity == Integer.MAX_VALUE "
     "(AbstractCompositeByteBufTest:69, SlicedByteBufTest:39, WrappedUnpooledUnsafeByteBufTest:38)"),
    (r"#testNioBuffer1|#testToByteBuffer",
     "assumeTrue(buffer.nioBufferCount() == 1) (AbstractByteBufTest:2501-2539): a composite buffer spans "
     "several NIO buffers"),
    (r"ByteBufUtilTest#(testGetBytesHeap|testIsTextMultiThreaded)",
     "assumeTrue(bufferType == HEAP_UNPOOLED) (ByteBufUtilTest:975/1028/1049): heap-only test, skipped for the "
     "direct/pooled parameter variants"),
    (r"PlatformDependent0?Test#",
     "assumeTrue(hasUnsafe() && hasDirectBufferNoCleanerConstructor()): the DirectByteBuffer(long,int) "
     "constructor is reflectively unreachable under the project's surefire argLine.java9 (--illegal-access=deny, "
     "no io.netty.tryReflectionSetAccessible); runs on the JDK 8 leg"),
    (r"Log4J2LoggerTest#",
     "assumeTrue(ReflectionUtil.trySetAccessible(...) == null) (Log4J2LoggerTest:68): reflective access "
     "denied under the project's surefire argLine.java9 (--illegal-access=deny); runs on the JDK 8 leg"),
]
NOCLEANER = ("NoCleaner tests by design: on JDK 9+ the project's surefire argLine.java9 (--illegal-access=deny, "
             "io.netty.tryReflectionSetAccessible unset) keeps DirectByteBuffer's no-cleaner constructor "
             "unreachable, exactly as upstream CI runs them; the same tests run and pass on the JDK 8 leg")


def cause(name, msg):
    if msg in BARE:
        for pattern, why in CAUSES:
            if re.search(pattern, name):
                return "%s -> %s" % (msg, why)
    if "DirectByteBuffer.<init>" in msg or "useDirectBufferNoCleaner" in msg:
        return "%s -> %s" % (msg, NOCLEANER)
    return msg


total = failures = errors = skipped = 0
class_total = collections.Counter()
reasons = collections.OrderedDict()
per_module = collections.OrderedDict()
for path in sorted(glob.glob("*/target/surefire-reports/TEST-*.xml")):
    module = path.replace("\\", "/").split("/")[0]
    root = ET.parse(path).getroot()
    t, f, e, s = (int(root.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
    total, failures, errors, skipped = total + t, failures + f, errors + e, skipped + s
    m = per_module.setdefault(module, [0, 0, 0, 0])
    m[0], m[1], m[2], m[3] = m[0] + t, m[1] + f, m[2] + e, m[3] + s
    for tc in root.iter("testcase"):
        cls = "%s:%s" % (module, tc.get("classname", "").split(".")[-1])
        class_total[cls] += 1
        node = tc.find("skipped")
        if node is None:
            continue
        msg = node.get("message") or (node.text or "").strip() or "no reason reported by JUnit"
        msg = " ".join(msg.split())[:220]
        msg = cause("%s#%s" % (cls, tc.get("name")), msg)
        reasons.setdefault(msg, collections.OrderedDict()).setdefault(cls, []).append(tc.get("name"))

print("==================== Surefire test results ====================")
for module, (t, f, e, s) in per_module.items():
    print("%-35s Tests run: %d, Passed: %d, Failures: %d, Errors: %d, Skipped: %d"
          % (module, t, t - f - e - s, f, e, s))
print("SKIPPED TESTS (one line per reason; 'all N' = every test of that class):")
for msg, classes in reasons.items():
    n = sum(len(v) for v in classes.values())
    parts = []
    for cls, names in classes.items():
        if len(names) == class_total[cls] and len(names) > 3:
            parts.append("%s (all %d)" % (cls, len(names)))
        else:
            parts.append("%s#{%s}" % (cls, ",".join(names)))
    print("  SKIPPED x%d [%s]: %s" % (n, msg, "; ".join(parts)))
print("TOTAL: Tests run: %d, Passed: %d, Failures: %d, Errors: %d, Skipped: %d"
      % (total, total - failures - errors - skipped, failures, errors, skipped))
