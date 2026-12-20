public final class SpecialTest {
    public static void main(String[] args) {
        boolean value0 = Special.available(8);
        if (value0 != false) throw new AssertionError("Special example 0: expected false, got " + value0);
        System.out.println("PASS original");
    }
}
