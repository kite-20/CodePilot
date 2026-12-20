public final class BookshelfRegression {
    public static void main(String[] args) {
        for (int mask = 0; mask < 8; mask++) {
            boolean visible = Bookshelf.list(mask >= 4, (mask & 2) != 0, mask % 2 == 1);
            if (visible != (mask == 3 || mask == 5 || mask == 7)) throw new AssertionError("edition " + mask);
        }
        System.out.println("PASS regression");
    }
}
