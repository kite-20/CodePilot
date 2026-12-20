public final class CourierTest {
    public static void main(String[] args) {
        boolean got = Courier.surcharge(true, false, false);
        if (got != false) throw new AssertionError("Courier(true, false, false) expected false, got " + got);
        System.out.println("PASS original");
    }
}
