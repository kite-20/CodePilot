public final class CrateTest {
    public static void main(String[] args) {
        Object result0 = Crate.label("Z,A,Z");
        if (!java.util.Objects.equals(result0, "Z|A")) {
            throw new AssertionError("Crate example 0: expected " + "Z|A" + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
