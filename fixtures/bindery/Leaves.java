final class Leaves {
    static int count(int pages) {
        return Math.ceilDiv(pages, 2);
    }
    static int covers(int pages) { return 2; }
}
