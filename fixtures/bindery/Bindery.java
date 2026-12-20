final class Bindery {
    static String style(int pages) {
        return Spine.reinforce(Leaves.count(pages)) ? "HEAVY" : "LIGHT";
    }
}
