final class Manifest {
    static int uncovered(int total, int booked) {
        return Math.max(total - booked, 0);
    }
}
