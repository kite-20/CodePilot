final class Dispatch {
    static boolean release(boolean frozen, boolean paid, boolean credit) {
        return !frozen && paid || credit;
    }
}
