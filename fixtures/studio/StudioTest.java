public final class StudioTest {
    public static void main(String[] args) {
        boolean value0 = Studio.open(15);
        if (value0 != true) throw new AssertionError("Studio example 0: expected true, got " + value0);
        System.out.println("PASS original");
    }
}
