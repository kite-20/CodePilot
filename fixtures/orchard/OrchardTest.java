public final class OrchardTest {
    public static void main(String[] args) {
        boolean got = Orchard.collect(20);
        if (got != true) throw new AssertionError("Orchard(20) expected true, got " + got);
        System.out.println("PASS original");
    }
}
