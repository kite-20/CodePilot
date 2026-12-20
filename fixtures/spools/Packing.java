final class Packing {
    static int complete(int cm) {
        return cm / 300;
    }
    static int complete(long cm) { return (int)(cm / 100); }
}
