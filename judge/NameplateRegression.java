import java.util.*;

public final class NameplateRegression {
    public static void main(String[] args) {
        Object actual0 = Nameplate.label("   ", null);
        if (!Objects.equals(actual0, "Guest")) {
            throw new AssertionError("Nameplate case 0: expected " + "Guest" + ", got " + actual0);
        }
        Object actual1 = Nameplate.label(null, null);
        if (!Objects.equals(actual1, "Guest")) {
            throw new AssertionError("Nameplate case 1: expected " + "Guest" + ", got " + actual1);
        }
        Object actual2 = Nameplate.label(" X ", "Yu");
        if (!Objects.equals(actual2, "X")) {
            throw new AssertionError("Nameplate case 2: expected " + "X" + ", got " + actual2);
        }
        Object actual3 = Nameplate.label("", "  ");
        if (!Objects.equals(actual3, "Guest")) {
            throw new AssertionError("Nameplate case 3: expected " + "Guest" + ", got " + actual3);
        }
        Object actual4 = Nameplate.label("Ada", null);
        if (!Objects.equals(actual4, "Ada")) {
            throw new AssertionError("Nameplate case 4: expected " + "Ada" + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
