import java.io.*;
import java.util.HashMap;

/**
 * exp38-B: Java 反序列化 —— 流结构取证 + readObject 钩子 + JEP 290 过滤。
 * 全部为防御性教学演示，不含任何利用链。
 */
public class SerDemo implements Serializable {
    private static final long serialVersionUID = 1L;
    private String name;
    private int value;

    public SerDemo(String name, int value) { this.name = name; this.value = value; }

    // readObject 是反序列化的"钩子"：流数据 → 对象的过程中会被自动回调
    private void readObject(ObjectInputStream in) throws Exception {
        in.defaultReadObject();
        System.out.println("  [钩子] readObject 被调用! name=" + name + " value=" + value);
    }

    public static void main(String[] args) throws Exception {
        // ---- 1. 序列化，看字节流魔数与结构 ----
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        try (ObjectOutputStream oos = new ObjectOutputStream(bos)) {
            oos.writeObject(new SerDemo("demo", 42));
        }
        byte[] bytes = bos.toByteArray();
        System.out.println("=== 1. 序列化流字节（前 32 字节）===");
        System.out.println("总长度 = " + bytes.length + " 字节");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < Math.min(32, bytes.length); i++) {
            sb.append(String.format("%02x ", bytes[i]));
            if ((i + 1) % 16 == 0) sb.append("\n");
        }
        System.out.println(sb);
        System.out.println("魔数 ac ed = STREAM_MAGIC, 版本 00 05 = STREAM_VERSION");

        // ---- 2. 反序列化，观察 readObject 钩子被调用 ----
        System.out.println("\n=== 2. 反序列化触发 readObject ===");
        Object o = new ObjectInputStream(new ByteArrayInputStream(bytes)).readObject();
        System.out.println("  还原对象 = " + o.getClass().getName());

        // ---- 3. HashMap 的 hashCode/equals 也会在反序列化中被调用（gadget 的入口面）----
        System.out.println("\n=== 3. HashMap 反序列化会调用 hashCode/equals ===");
        HashMap<String, String> map = new HashMap<>();
        map.put("k1", "v1");
        bos.reset();
        try (ObjectOutputStream oos = new ObjectOutputStream(bos)) { oos.writeObject(map); }
        Object m2 = new ObjectInputStream(new ByteArrayInputStream(bos.toByteArray())).readObject();
        System.out.println("  HashMap 还原成功 size=" + ((HashMap<?, ?>) m2).size());
        System.out.println("  （putVal 阶段会调 key.hashCode() —— 这就是『链式调用』的起点）");

        // ---- 4. JEP 290: ObjectInputFilter 白名单拦截 ----
        System.out.println("\n=== 4. JEP 290 过滤器拦截非白名单类 ===");
        ObjectInputStream ois = new ObjectInputStream(new ByteArrayInputStream(bytes));
        ois.setObjectInputFilter(info -> {
            if (info.serialClass() != null && !info.serialClass().getName().equals("SerDemo")
                    && !info.serialClass().getName().startsWith("java.")) {
                System.out.println("  [过滤器] 拦截: " + info.serialClass().getName());
                return ObjectInputFilter.Status.REJECTED;
            }
            return ObjectInputFilter.Status.ALLOWED;
        });
        try {
            Object ok = ois.readObject();
            System.out.println("  白名单内类放行: " + ok.getClass().getName());
        } catch (InvalidClassException e) {
            System.out.println("  被拒绝: " + e.getMessage());
        }

        // 对照：把一个不在白名单的类也走一遍（模拟 gadget 被拒）
        bos.reset();
        try (ObjectOutputStream oos = new ObjectOutputStream(bos)) { oos.writeObject(new java.util.Date()); }
        ObjectInputStream ois2 = new ObjectInputStream(new ByteArrayInputStream(bos.toByteArray()));
        ois2.setObjectInputFilter(info -> {
            if (info.serialClass() != null && info.serialClass() == java.util.Date.class) {
                System.out.println("  [过滤器] 拦截: java.util.Date");
                return ObjectInputFilter.Status.REJECTED;
            }
            return ObjectInputFilter.Status.ALLOWED;
        });
        try {
            ois2.readObject();
        } catch (InvalidClassException e) {
            System.out.println("  java.util.Date 被 JEP 290 过滤器拒绝 -> " + e.getMessage());
        }
    }
}
