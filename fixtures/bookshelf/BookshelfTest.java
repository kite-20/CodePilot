public final class BookshelfTest {
    public static void main(String[] args) {
        boolean got = Bookshelf.list(true, false, false);
        if (got != false) throw new AssertionError("Bookshelf(true, false, false) expected false, got " + got);
        System.out.println("PASS original");
    }
}
