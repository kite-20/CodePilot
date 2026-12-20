public final class EnrolTest {
    public static void main(String[] args) {
        boolean value0 = Enrol.allow(true,false,false);
        if (value0 != false) throw new AssertionError("Enrol example 0: expected false, got " + value0);
        System.out.println("PASS original");
    }
}
