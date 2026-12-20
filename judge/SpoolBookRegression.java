public final class SpoolBookRegression {
    public static void main(String[] args) {
        Object result0 = SpoolBook.receive(20);
        if (!java.util.Objects.equals(result0, 0)) {
            throw new AssertionError("SpoolBook example 0: expected " + 0 + ", got " + result0);
        }
        Object result1 = SpoolBook.receive(369);
        if (!java.util.Objects.equals(result1, 0)) {
            throw new AssertionError("SpoolBook example 1: expected " + 0 + ", got " + result1);
        }
        Object result2 = SpoolBook.receive(370);
        if (!java.util.Objects.equals(result2, 1)) {
            throw new AssertionError("SpoolBook example 2: expected " + 1 + ", got " + result2);
        }
        Object result3 = SpoolBook.receive(720);
        if (!java.util.Objects.equals(result3, 2)) {
            throw new AssertionError("SpoolBook example 3: expected " + 2 + ", got " + result3);
        }
        Object result4 = SpoolBook.receive(1120);
        if (!java.util.Objects.equals(result4, 3)) {
            throw new AssertionError("SpoolBook example 4: expected " + 3 + ", got " + result4);
        }
        System.out.println("PASS regression");
    }
}
