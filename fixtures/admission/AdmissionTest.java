public final class AdmissionTest {
    static void verify(int years, boolean expected) {
        boolean actual = Gate.canEnter(years);
        if (actual != expected) {
            throw new AssertionError("age " + years + ": expected " + expected + ", got " + actual);
        }
    }

    public static void main(String[] args) {
        verify(17, false);
        verify(19, true);
        verify(18, true);
    }
}
