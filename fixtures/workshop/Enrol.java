final class Enrol {
    static boolean allow(boolean member, boolean invited, boolean seats) {
        return member || invited && seats;
    }
}
