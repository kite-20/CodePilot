final class Bookshelf {
    static boolean list(boolean digital, boolean preview, boolean released) {
        return digital || preview && released;
    }
}
