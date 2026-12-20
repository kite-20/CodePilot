final class Fleet {
    static int boats(int waiting) {
        return waiting / 14;
    }
    static int coaches(int waiting) { return waiting / 14 + 1; }
}
