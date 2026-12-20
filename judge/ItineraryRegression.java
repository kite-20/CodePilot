import java.util.*;

public final class ItineraryRegression {
    public static void main(String[] args) {
        Object actual0 = Itinerary.back(new String[]{"A","B","A"});
        if (!Objects.equals(actual0, "A/B/A")) {
            throw new AssertionError("Itinerary case 0: expected " + "A/B/A" + ", got " + actual0);
        }
        Object actual1 = Itinerary.back(new String[]{});
        if (!Objects.equals(actual1, "")) {
            throw new AssertionError("Itinerary case 1: expected " + "" + ", got " + actual1);
        }
        Object actual2 = Itinerary.back(new String[]{"Z"});
        if (!Objects.equals(actual2, "Z")) {
            throw new AssertionError("Itinerary case 2: expected " + "Z" + ", got " + actual2);
        }
        if (!Itinerary.back(new String[]{"D","A","C"}).equals("C/A/D")) {
            throw new AssertionError("itinerary independent asymmetric case");
        }
        System.out.println("PASS regression");
    }
}
