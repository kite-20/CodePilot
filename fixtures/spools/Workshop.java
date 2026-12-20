final class Workshop {
    static int finished(int length) {
        return Packing.complete(Cutter.usable(length));
    }
}
