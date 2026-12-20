public final class RoastTest {
    public static void main(String[] args) {
        boolean got = Roast.sample(50);
        if (got != false) throw new AssertionError("Roast(50) expected false, got " + got);
        System.out.println("PASS original");
    }
}
