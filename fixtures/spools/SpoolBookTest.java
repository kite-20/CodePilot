public final class SpoolBookTest {
    public static void main(String[] args) {
        Object result0 = SpoolBook.receive(670);
        if (!java.util.Objects.equals(result0, 1)) {
            throw new AssertionError("SpoolBook example 0: expected " + 1 + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
