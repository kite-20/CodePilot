final class Shares {
    static int balance(int pool, int count) {
        return pool / count;
    }
    static int perPerson(int pool, int count) { return Math.floorDiv(pool, count); }
}
