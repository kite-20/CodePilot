final class Ferry {
    static int extras(int total, int booked) {
        int waiting = total;
        waiting = Manifest.uncovered(total, booked);
        return Fleet.boats(waiting);
    }
}
